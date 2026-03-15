"""
Motore sillogistico per la valutazione delle clausole vessatorie.

Implementa il ragionamento deduttivo classico:
  Premessa Maggiore (P1): regola giuridica generale
  Premessa Minore  (P2): fatto specifico della clausola
  Conclusione      (C):  la clausola è/non è vessatoria

La pipeline:
  1. Keyword scan → trigger rules
  2. VectorStore retrieval → regole semanticamente vicine
  3. LLM → formula premessa minore e valuta la conclusione
"""

import re
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


class Severity(str, Enum):
    NONE = "nessuna"
    LOW = "bassa"
    MEDIUM = "media"
    HIGH = "alta"
    VERY_HIGH = "molto_alta"


@dataclass
class SyllogisticStep:
    """Un singolo passo del ragionamento sillogistico."""
    rule_name: str
    major_premise: str          # P1: la legge
    minor_premise: str          # P2: il fatto della clausola
    conclusion: str             # C: il giudizio
    article_ref: str            # es. "art33_co2_e"
    severity: Severity
    confidence: float           # 0.0 – 1.0
    triggered_by: str           # "keyword" | "semantic" | "llm"


@dataclass
class SyllogisticAnalysis:
    """Risultato completo dell'analisi di una clausola."""
    clause_id: int
    clause_text: str
    is_unfair: bool
    overall_severity: Severity
    confidence: float
    steps: List[SyllogisticStep] = field(default_factory=list)
    relevant_articles: List[str] = field(default_factory=list)
    keywords_found: List[str] = field(default_factory=list)
    summary: str = ""
    recommendation: str = ""


class SyllogismEngine:
    """
    Motore che applica il ragionamento sillogistico alle clausole contrattuali.
    Si integra con il VectorStore (GraphRAG) e con l'LLM (Ollama).
    """

    # Soglia di confidenza minima per dichiarare una clausola vessatoria
    CONFIDENCE_THRESHOLD = 0.55

    # Peso dei tre canali di rilevamento
    WEIGHT_KEYWORD = 0.4
    WEIGHT_SEMANTIC = 0.35
    WEIGHT_LLM = 0.25

    def __init__(
        self,
        vector_store=None,
        llm_analyzer=None,
        rules: Optional[List[Dict[str, Any]]] = None,
    ):
        self.vector_store = vector_store
        self.llm_analyzer = llm_analyzer

        # Carica regole locali (da legal_knowledge_base)
        if rules is None:
            from legal_knowledge_base import SYLLOGISM_RULES
            rules = SYLLOGISM_RULES
        self.rules = rules

        # Precompila i keyword pattern per ogni regola
        self._compiled_rules = self._compile_rules(rules)

    def _compile_rules(self, rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Pre-compila i pattern regex dai trigger_keywords."""
        compiled = []
        for rule in rules:
            patterns = [
                re.compile(re.escape(kw), re.IGNORECASE)
                for kw in rule.get("trigger_keywords", [])
            ]
            compiled.append({**rule, "_patterns": patterns})
        return compiled

    # ------------------------------------------------------------------
    # API pubblica
    # ------------------------------------------------------------------

    def analyze(self, clause_id: int, clause_text: str) -> SyllogisticAnalysis:
        """
        Analizza una clausola in tre fasi:
          1. Keyword scan (veloce, deterministico)
          2. Retrieval semantico via VectorStore
          3. Valutazione LLM (opzionale, più lenta)
        """
        analysis = SyllogisticAnalysis(
            clause_id=clause_id,
            clause_text=clause_text,
            is_unfair=False,
            overall_severity=Severity.NONE,
            confidence=0.0,
        )

        # --- Fase 1: keyword scan ---
        kw_steps, kw_found = self._keyword_scan(clause_text)
        analysis.keywords_found = kw_found
        analysis.steps.extend(kw_steps)

        # --- Fase 2: retrieval semantico ---
        if self.vector_store:
            sem_steps, sem_articles = self._semantic_retrieval(clause_text)
            analysis.steps.extend(sem_steps)
            analysis.relevant_articles = sem_articles

        # --- Fase 3: analisi LLM ---
        if self.llm_analyzer:
            llm_steps = self._llm_analysis(clause_text, analysis.steps)
            analysis.steps.extend(llm_steps)

        # --- Aggregazione finale ---
        self._aggregate(analysis)
        return analysis

    # ------------------------------------------------------------------
    # Fase 1: Keyword scan
    # ------------------------------------------------------------------

    def _keyword_scan(
        self, clause_text: str
    ) -> tuple[List[SyllogisticStep], List[str]]:
        """Scansione rapida tramite keyword per trigger diretti."""
        steps = []
        all_keywords_found = []

        for rule in self._compiled_rules:
            found_kws = []
            for pattern in rule["_patterns"]:
                if pattern.search(clause_text):
                    found_kws.append(pattern.pattern)

            if not found_kws:
                continue

            all_keywords_found.extend(found_kws)
            clause_short = clause_text[:80].replace("\n", " ") + "…"

            minor_premise = (
                f"La clausola contiene i seguenti indicatori: {', '.join(found_kws)}. "
                f"Testo: «{clause_short}»"
            )
            conclusion = rule["conclusion_template"].format(
                clause_text_short=clause_short
            )

            steps.append(SyllogisticStep(
                rule_name=rule["name"],
                major_premise=rule["major_premise"],
                minor_premise=minor_premise,
                conclusion=conclusion,
                article_ref=rule["article_ref"],
                severity=Severity(rule["severity"]),
                confidence=self.WEIGHT_KEYWORD,
                triggered_by="keyword"
            ))

        return steps, all_keywords_found

    # ------------------------------------------------------------------
    # Fase 2: Retrieval semantico (GraphRAG)
    # ------------------------------------------------------------------

    def _semantic_retrieval(
        self, clause_text: str
    ) -> tuple[List[SyllogisticStep], List[str]]:
        """Recupera regole semanticamente vicine tramite VectorStore."""
        steps = []
        article_titles = []

        # Recupera articoli di legge rilevanti
        articles = self.vector_store.retrieve_relevant_articles(clause_text, n_results=4)
        article_titles = [a["title"] for a in articles if a["relevance_score"] > 0.3]

        # Recupera sillogismi rilevanti
        syl_rules = self.vector_store.retrieve_relevant_syllogisms(clause_text, n_results=3)

        for rule in syl_rules:
            if rule["relevance_score"] < 0.3:
                continue

            clause_short = clause_text[:80].replace("\n", " ") + "…"
            confidence = rule["relevance_score"] * self.WEIGHT_SEMANTIC

            # Premessa minore costruita con il contesto semantico
            minor_premise = (
                f"Analisi semantica indica affinità con la categoria '{rule['name']}' "
                f"(score: {rule['relevance_score']:.2f}). "
                f"Clausola: «{clause_short}»"
            )
            conclusion = rule["conclusion_template"].format(
                clause_text_short=clause_short
            ) if "{clause_text_short}" in rule["conclusion_template"] else rule["conclusion_template"]

            steps.append(SyllogisticStep(
                rule_name=rule["name"] + " [semantico]",
                major_premise=rule["major_premise"],
                minor_premise=minor_premise,
                conclusion=conclusion,
                article_ref=rule["article_ref"],
                severity=Severity(rule["severity"]),
                confidence=confidence,
                triggered_by="semantic"
            ))

        return steps, article_titles

    # ------------------------------------------------------------------
    # Fase 3: Analisi LLM
    # ------------------------------------------------------------------

    def _llm_analysis(
        self, clause_text: str, existing_steps: List[SyllogisticStep]
    ) -> List[SyllogisticStep]:
        """Chiede all'LLM di completare il sillogismo con ragionamento profondo."""
        if not self.llm_analyzer:
            return []

        # Costruisci contesto con i passi già trovati
        context_parts = []
        for step in existing_steps[:3]:  # max 3 passi per contesto
            context_parts.append(f"- {step.rule_name}: {step.conclusion}")
        context = "\n".join(context_parts) if context_parts else "Nessun trigger diretto."

        result = self.llm_analyzer.evaluate_clause_syllogistically(
            clause_text=clause_text,
            existing_findings=context
        )

        if not result:
            return []

        steps = []
        for finding in result.get("syllogistic_steps", []):
            try:
                sev = Severity(finding.get("severity", "media"))
            except ValueError:
                sev = Severity.MEDIUM

            steps.append(SyllogisticStep(
                rule_name=finding.get("rule_name", "Analisi LLM"),
                major_premise=finding.get("major_premise", ""),
                minor_premise=finding.get("minor_premise", ""),
                conclusion=finding.get("conclusion", ""),
                article_ref=finding.get("article_ref", ""),
                severity=sev,
                confidence=finding.get("confidence", 0.5) * self.WEIGHT_LLM,
                triggered_by="llm"
            ))

        return steps

    # ------------------------------------------------------------------
    # Aggregazione
    # ------------------------------------------------------------------

    def _aggregate(self, analysis: SyllogisticAnalysis) -> None:
        """Calcola confidenza aggregata, severity complessiva e giudizio finale."""
        if not analysis.steps:
            analysis.is_unfair = False
            analysis.overall_severity = Severity.NONE
            analysis.confidence = 0.0
            analysis.summary = "Nessun indicatore di vessatorietà rilevato."
            analysis.recommendation = "La clausola sembra conforme. Verifica comunque con un legale."
            return

        # Peso per severity
        severity_weight = {
            Severity.NONE: 0.0,
            Severity.LOW: 0.2,
            Severity.MEDIUM: 0.5,
            Severity.HIGH: 0.8,
            Severity.VERY_HIGH: 1.0,
        }

        # Confidence aggregata (max + media ponderata)
        max_conf = max(s.confidence for s in analysis.steps)
        avg_conf = sum(s.confidence for s in analysis.steps) / len(analysis.steps)
        analysis.confidence = round(0.6 * max_conf + 0.4 * avg_conf, 3)

        # Severity: prendi la più alta tra tutti i passi
        max_sev = max(
            analysis.steps,
            key=lambda s: severity_weight.get(s.severity, 0)
        ).severity
        analysis.overall_severity = max_sev

        # Giudizio
        analysis.is_unfair = analysis.confidence >= self.CONFIDENCE_THRESHOLD

        # Summary
        rule_names = list({s.rule_name.replace(" [semantico]", "") for s in analysis.steps})
        analysis.summary = (
            f"{'CLAUSOLA VESSATORIA' if analysis.is_unfair else 'Clausola probabilmente valida'} "
            f"— confidenza {analysis.confidence:.0%} | severity: {analysis.overall_severity.value}. "
            f"Profili rilevati: {', '.join(rule_names[:3])}."
        )

        # Raccomandazione
        if analysis.is_unfair:
            articles = ", ".join(analysis.relevant_articles[:2]) or "art. 33 Cod. Consumo"
            analysis.recommendation = (
                f"⚠️  La clausola presenta profili di vessatorietà ai sensi del Codice del "
                f"Consumo (D.Lgs. 206/2005). Potrebbe essere NULLA ai sensi dell'art. 36. "
                f"Riferimenti: {articles}. Si consiglia consulenza legale."
            )
        else:
            analysis.recommendation = (
                "✓ Nessun profilo critico rilevato. Verifica comunque con un legale "
                "per una valutazione definitiva."
            )

    def format_report(self, analysis: SyllogisticAnalysis) -> str:
        """Formatta il risultato dell'analisi in un report leggibile."""
        lines = [
            "=" * 65,
            f"ANALISI CLAUSOLA #{analysis.clause_id}",
            "=" * 65,
            f"Testo: {analysis.clause_text[:200]}{'…' if len(analysis.clause_text) > 200 else ''}",
            "",
            f"GIUDIZIO: {'🔴 PRESUMIBILMENTE VESSATORIA' if analysis.is_unfair else '🟢 NESSUN PROFILO CRITICO'}",
            f"Confidenza: {analysis.confidence:.0%}",
            f"Severity: {analysis.overall_severity.value.upper()}",
            "",
        ]

        if analysis.keywords_found:
            lines.append(f"Keyword trovate: {', '.join(analysis.keywords_found[:5])}")

        if analysis.relevant_articles:
            lines.append(f"Articoli rilevanti: {', '.join(analysis.relevant_articles[:3])}")

        lines.append("")
        lines.append("RAGIONAMENTO SILLOGISTICO:")
        lines.append("-" * 40)

        for i, step in enumerate(analysis.steps, 1):
            lines += [
                f"{i}. {step.rule_name} [{step.triggered_by}]",
                f"   P1 (legge): {step.major_premise[:120]}…",
                f"   P2 (fatto): {step.minor_premise[:120]}…",
                f"   C:  {step.conclusion[:120]}",
                f"   → Art. {step.article_ref} | severity: {step.severity.value} | conf: {step.confidence:.2f}",
                "",
            ]

        lines += [
            "RACCOMANDAZIONE:",
            analysis.recommendation,
            "=" * 65,
        ]

        return "\n".join(lines)
