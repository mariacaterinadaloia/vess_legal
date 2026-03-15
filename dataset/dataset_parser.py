"""
Parser: trasforma i RawDecision grezzi in esempi strutturati per il dataset.

Per ogni provvedimento/sentenza estrae:
  - La clausola o il frammento contrattuale citato
  - Il giudizio (vessatoria: sì/no)
  - Il profilo di vessatorietà (articolo applicato)
  - Il ragionamento sillogistico della corte/AGCM

Output: DatasetEntry (formato pronto per JSONL + ChromaDB)
"""

import re
import json
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class DatasetEntry:
    """
    Singolo esempio nel dataset.
    Formato standardizzato per training, eval e GraphRAG indexing.
    """
    entry_id: str
    source: str                      # "agcm" | "eurlex" | "clic" | "caselaw_it" | "synthetic"
    language: str                    # "it" | "en"

    # Testo della clausola
    clause_text: str

    # Etichetta principale
    is_unfair: bool
    confidence: float                # 0.0-1.0 (1.0 = certo, es. da AGCM ufficiale)

    # Classificazione
    severity: str                    # "nessuna" | "bassa" | "media" | "alta" | "molto_alta"
    unfair_category: str             # es. "esclusione_responsabilita"
    article_refs: List[str]          # es. ["art33_co2_a", "art36"]

    # Ragionamento sillogistico (P1 + P2 → C)
    major_premise: str               # P1: la norma
    minor_premise: str               # P2: i fatti della clausola
    conclusion: str                  # C: giudizio

    # Provenianza
    source_id: str                   # ID del provvedimento originale
    source_title: str
    source_date: str
    source_url: str

    # Extra
    keywords: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_jsonl(self) -> str:
        """Serializza in formato JSONL."""
        return json.dumps({
            "id": self.entry_id,
            "source": self.source,
            "language": self.language,
            "clause": self.clause_text,
            "label": {
                "is_unfair": self.is_unfair,
                "confidence": self.confidence,
                "severity": self.severity,
                "category": self.unfair_category,
                "article_refs": self.article_refs,
            },
            "syllogism": {
                "major_premise": self.major_premise,
                "minor_premise": self.minor_premise,
                "conclusion": self.conclusion,
            },
            "keywords": self.keywords,
            "source_meta": {
                "id": self.source_id,
                "title": self.source_title,
                "date": self.source_date,
                "url": self.source_url,
            },
        }, ensure_ascii=False)

    def to_training_prompt(self) -> Dict[str, str]:
        """
        Formato per fine-tuning in stile istruzione.
        Compatible con Ollama Modelfile e llama.cpp.
        """
        prompt = (
            f"Analizza la seguente clausola contrattuale e determina se è "
            f"vessatoria ai sensi del Codice del Consumo (D.Lgs. 206/2005).\n\n"
            f"CLAUSOLA:\n{self.clause_text}\n\n"
            f"Applica il ragionamento sillogistico (P1 + P2 → C) e fornisci "
            f"il giudizio in formato JSON."
        )
        response = json.dumps({
            "is_unfair": self.is_unfair,
            "severity": self.severity,
            "category": self.unfair_category,
            "article_refs": self.article_refs,
            "syllogism": {
                "major_premise": self.major_premise,
                "minor_premise": self.minor_premise,
                "conclusion": self.conclusion,
            },
            "keywords": self.keywords,
        }, ensure_ascii=False, indent=2)

        return {
            "prompt": prompt,
            "response": response,
            # Formato Alpaca/Ollama
            "instruction": "Sei un esperto di diritto del consumo italiano. Analizza la clausola e determina se è vessatoria.",
            "input": self.clause_text,
            "output": response,
        }


# ---------------------------------------------------------------------------
# Parser principale
# ---------------------------------------------------------------------------

class DecisionParser:
    """
    Estrae DatasetEntry strutturati da RawDecision grezzi.
    Strategie diverse per AGCM, EUR-Lex, CLiC.
    """

    # Pattern per identificare clausole citate nei provvedimenti AGCM
    CLAUSE_PATTERNS = [
        # «Testo della clausola» (virgolette italiane)
        r'[«"]\s*(.{40,500}?)\s*[»"]',
        # "Testo della clausola" (virgolette dritte)
        r'"(.{40,500}?)"',
        # Clausola n. X: testo
        r'(?:clausola|art(?:icolo)?)\s*n?\.?\s*\d+\s*[:\-]\s*(.{40,500}?)(?=\n|clausola|art(?:icolo)?)',
        # Il professionista ha inserito la seguente clausola: testo
        r'(?:clausola|previsione|disposizione)\s+(?:che|la quale|secondo cui)\s+(.{40,500}?)(?=[;.\n])',
    ]

    # Pattern per il giudizio di vessatorietà nel testo
    UNFAIR_VERDICT_PATTERNS = [
        r'(?:è|risulta|si considera|si ritiene|è stata ritenuta)\s+(?:pertanto\s+)?vessel?ator(?:ia|io)',
        r'clausola\s+(?:è\s+)?nulla\s+(?:ai sensi|per effetto)\s+dell.art',
        r'profilo\s+(?:di\s+)?vessel?atoriet',
        r'squilibrio\s+significativo',
        r'declaratoria\s+di\s+vessel?atoriet',
        r'nullità\s+di\s+protezione',
    ]

    FAIR_VERDICT_PATTERNS = [
        r'non\s+(?:è|risulta|si considera)\s+vessel?ator',
        r'la\s+clausola\s+(?:è|risulta)\s+valida',
        r'non\s+presenta\s+profili\s+di\s+vessel?atoriet',
        r'insussistenza\s+del\s+carattere\s+vessel?atorio',
    ]

    # Mappa keyword → (categoria, articolo, severity)
    CATEGORY_MAP = {
        r'responsabilit': ("esclusione_responsabilita", "art33_co2_a", "molto_alta"),
        r'penale|risarcimento': ("penale_eccessiva", "art33_co2_e", "media"),
        r'recede|recesso': ("recesso_asimmetrico", "art33_co2_f", "alta"),
        r'modific.*unilateral|unilateral.*modific': ("modifica_unilaterale", "art33_co2_i", "alta"),
        r'proroga|rinnov.*automatic|tacit': ("proroga_tacita", "art33_co2_h", "media"),
        r'foro|tribunale|giurisdizione|arbitrat': ("foro_sfavorevole", "art33_co2_o", "alta"),
        r'prezzo.*aument|tariffa.*vari': ("variazione_prezzo", "art33_co2_l", "alta"),
        r'squilibrio': ("squilibrio_significativo", "art33_co1", "alta"),
    }

    def __init__(self):
        self._clause_res = [re.compile(p, re.DOTALL | re.IGNORECASE) for p in self.CLAUSE_PATTERNS]
        self._unfair_res = [re.compile(p, re.IGNORECASE) for p in self.UNFAIR_VERDICT_PATTERNS]
        self._fair_res = [re.compile(p, re.IGNORECASE) for p in self.FAIR_VERDICT_PATTERNS]
        self._cat_map = [
            (re.compile(pat, re.IGNORECASE), cat, art, sev)
            for pat, (cat, art, sev) in self.CATEGORY_MAP.items()
        ]

    def parse(self, raw_decision) -> List[DatasetEntry]:
        """
        Estrattore principale: dispatcha al parser corretto per fonte.
        """
        source = raw_decision.source

        if source == "agcm":
            return self._parse_agcm(raw_decision)
        elif source in ("eurlex", "eurlex_cgue"):
            return self._parse_eurlex(raw_decision)
        elif source == "clic":
            return self._parse_clic(raw_decision)
        elif source == "caselaw_it":
            return self._parse_caselaw(raw_decision)
        else:
            return self._parse_generic(raw_decision)

    # ------------------------------------------------------------------
    # Parser AGCM
    # ------------------------------------------------------------------

    def _parse_agcm(self, raw) -> List[DatasetEntry]:
        """
        Parser specializzato per i provvedimenti AGCM.
        
        I provvedimenti AGCM hanno struttura tipica:
        1. Titolo + numero procedimento
        2. Parti (professionista vs consumatori)
        3. Fatto (clausole impugnate citate tra virgolette)
        4. Diritto (motivazione giuridica)
        5. Dispositivo (accertamento / archiviazione)
        """
        entries = []
        text = raw.raw_text

        # Estrai tutte le clausole citate
        clause_candidates = self._extract_clause_candidates(text)

        # Determina il giudizio globale del provvedimento
        global_verdict = self._determine_verdict(text)

        for i, clause_text in enumerate(clause_candidates):
            if len(clause_text.strip()) < 30:
                continue

            # Cerca il contesto della clausola (100 caratteri prima e dopo)
            ctx_start = max(0, text.find(clause_text) - 200)
            ctx_end = min(len(text), text.find(clause_text) + len(clause_text) + 200)
            context = text[ctx_start:ctx_end]

            # Giudizio locale (potrebbe differire dal globale per clausola)
            local_verdict = self._determine_verdict(context)
            is_unfair = local_verdict if local_verdict is not None else global_verdict
            if is_unfair is None:
                is_unfair = True  # nei provvedimenti AGCM di accertamento, di default

            # Classifica la clausola
            category, article_ref, severity = self._classify_clause(clause_text)

            # Costruisci sillogismo
            p1, p2, conclusion = self._build_syllogism(
                clause_text, category, article_ref, is_unfair
            )

            entry_id = f"agcm_{raw.decision_id}_{i:03d}"
            entries.append(DatasetEntry(
                entry_id=entry_id,
                source="agcm",
                language="it",
                clause_text=clause_text.strip(),
                is_unfair=is_unfair,
                confidence=0.95,           # Alta: provvedimento ufficiale AGCM
                severity=severity if is_unfair else "nessuna",
                unfair_category=category if is_unfair else "nessuna",
                article_refs=[article_ref] if is_unfair else [],
                major_premise=p1,
                minor_premise=p2,
                conclusion=conclusion,
                source_id=raw.decision_id,
                source_title=raw.title,
                source_date=raw.date,
                source_url=raw.url,
                keywords=self._extract_keywords(clause_text),
            ))

        return entries

    # ------------------------------------------------------------------
    # Parser EUR-Lex
    # ------------------------------------------------------------------

    def _parse_eurlex(self, raw) -> List[DatasetEntry]:
        """
        Parser per sentenze CGUE.
        Estrae le clausole discusse e i principi giuridici stabiliti.
        """
        entries = []
        text = raw.raw_text

        # Nelle sentenze CGUE le clausole sono spesso nella sezione "Fatti"
        # e i principi nella sezione "Motivazione"
        facts_section = self._extract_section(text, ["Fatti", "Contesto normativo", "Causa principale"])
        reasoning_section = self._extract_section(text, ["Motivazione", "Sulla questione pregiudiziale"])

        clause_candidates = self._extract_clause_candidates(facts_section or text)

        for i, clause_text in enumerate(clause_candidates[:5]):  # max 5 per sentenza
            if len(clause_text) < 30:
                continue

            is_unfair = self._determine_verdict(reasoning_section or text)
            if is_unfair is None:
                continue  # sentenza EUR-Lex senza giudizio chiaro: salta

            category, article_ref, severity = self._classify_clause(clause_text)
            p1, p2, conclusion = self._build_syllogism(clause_text, category, article_ref, is_unfair)

            entries.append(DatasetEntry(
                entry_id=f"eurlex_{raw.decision_id}_{i:03d}",
                source=raw.source,
                language="it",
                clause_text=clause_text.strip(),
                is_unfair=is_unfair,
                confidence=0.90,
                severity=severity if is_unfair else "nessuna",
                unfair_category=category if is_unfair else "nessuna",
                article_refs=[article_ref] if is_unfair else [],
                major_premise=p1,
                minor_premise=p2,
                conclusion=conclusion,
                source_id=raw.decision_id,
                source_title=raw.title,
                source_date=raw.date,
                source_url=raw.url,
                keywords=self._extract_keywords(clause_text),
            ))

        return entries

    # ------------------------------------------------------------------
    # Parser CLiC (inglese → converte metadati, traduzione separata)
    # ------------------------------------------------------------------

    def _parse_clic(self, raw) -> List[DatasetEntry]:
        """Parser per clausole CLiC (inglese, da tradurre separatamente)."""
        is_unfair = raw.metadata.get("is_unfair", False)
        category_en = raw.metadata.get("category", "")
        article_ref = raw.metadata.get("article_ref", "art33_co1")

        # Mappa categoria inglese → italiana
        cat_it_map = {
            "Limitation of liability": "esclusione_responsabilita",
            "Unilateral change": "modifica_unilaterale",
            "Unilateral termination": "recesso_asimmetrico",
            "Content removal": "limitazione_azioni",
            "Contract by using": "clausole_occulte",
            "Jurisdiction": "foro_sfavorevole",
            "Arbitration": "foro_sfavorevole",
        }
        category = cat_it_map.get(category_en, "squilibrio_significativo")

        p1, p2, conclusion = self._build_syllogism(
            raw.raw_text, category, article_ref, is_unfair
        )

        return [DatasetEntry(
            entry_id=raw.decision_id,
            source="clic",
            language="en",              # clausola in inglese
            clause_text=raw.raw_text,
            is_unfair=is_unfair,
            confidence=0.85,            # Dataset accademico peer-reviewed
            severity="media" if is_unfair else "nessuna",
            unfair_category=category if is_unfair else "nessuna",
            article_refs=[article_ref] if is_unfair else [],
            major_premise=p1,
            minor_premise=p2,
            conclusion=conclusion,
            source_id=raw.decision_id,
            source_title=raw.title,
            source_date=raw.date,
            source_url=raw.url,
            keywords=self._extract_keywords(raw.raw_text),
            metadata=raw.metadata,
        )]

    def _parse_caselaw(self, raw) -> List[DatasetEntry]:
        return self._parse_generic(raw)

    def _parse_generic(self, raw) -> List[DatasetEntry]:
        """Parser generico per fonti non specificate."""
        clauses = self._extract_clause_candidates(raw.raw_text)
        entries = []
        for i, clause in enumerate(clauses[:3]):
            if len(clause) < 30:
                continue
            is_unfair = self._determine_verdict(raw.raw_text)
            if is_unfair is None:
                is_unfair = False
            category, article_ref, severity = self._classify_clause(clause)
            p1, p2, conclusion = self._build_syllogism(clause, category, article_ref, is_unfair)
            entries.append(DatasetEntry(
                entry_id=f"generic_{raw.decision_id}_{i}",
                source=raw.source,
                language="it",
                clause_text=clause.strip(),
                is_unfair=is_unfair,
                confidence=0.6,
                severity=severity if is_unfair else "nessuna",
                unfair_category=category if is_unfair else "nessuna",
                article_refs=[article_ref] if is_unfair else [],
                major_premise=p1,
                minor_premise=p2,
                conclusion=conclusion,
                source_id=raw.decision_id,
                source_title=raw.title,
                source_date=raw.date,
                source_url=raw.url,
                keywords=self._extract_keywords(clause),
            ))
        return entries

    # ------------------------------------------------------------------
    # Metodi di supporto
    # ------------------------------------------------------------------

    def _extract_clause_candidates(self, text: str) -> List[str]:
        """Estrae tutti i candidati clausola dal testo."""
        candidates = []
        seen = set()
        for pattern in self._clause_res:
            for m in pattern.finditer(text):
                clause = m.group(1).strip()
                key = clause[:60].lower()
                if key not in seen and len(clause) >= 30:
                    seen.add(key)
                    candidates.append(clause)
        return candidates

    def _determine_verdict(self, text: str) -> Optional[bool]:
        """Determina se il testo esprime un giudizio di vessatorietà."""
        unfair_hits = sum(1 for p in self._unfair_res if p.search(text))
        fair_hits = sum(1 for p in self._fair_res if p.search(text))
        if unfair_hits > fair_hits:
            return True
        if fair_hits > unfair_hits:
            return False
        return None  # indeterminato

    def _classify_clause(self, text: str) -> tuple[str, str, str]:
        """Classifica la clausola e ritorna (categoria, articolo, severity)."""
        for pattern, category, article_ref, severity in self._cat_map:
            if pattern.search(text):
                return category, article_ref, severity
        return "squilibrio_significativo", "art33_co1", "media"

    def _extract_keywords(self, text: str) -> List[str]:
        """Estrae keyword significative dalla clausola."""
        LEGAL_KEYWORDS = [
            "responsabilità", "penale", "recesso", "disdetta", "proroga",
            "modifica", "unilateral", "foro", "arbitrato", "prezzo",
            "risarcimento", "clausola", "inadempimento", "nullità",
        ]
        text_lower = text.lower()
        return [kw for kw in LEGAL_KEYWORDS if kw in text_lower]

    def _extract_section(self, text: str, section_names: List[str]) -> Optional[str]:
        """Estrae una sezione specifica da un documento strutturato."""
        for name in section_names:
            pattern = re.compile(
                rf'{re.escape(name)}\s*\n(.*?)(?=\n[A-Z][A-Za-z\s]{{3,}}\n|\Z)',
                re.DOTALL | re.IGNORECASE
            )
            m = pattern.search(text)
            if m:
                return m.group(1).strip()
        return None

    def _build_syllogism(
        self, clause_text: str, category: str, article_ref: str, is_unfair: bool
    ) -> tuple[str, str, str]:
        """Costruisce le premesse e la conclusione del sillogismo."""
        from legal_knowledge_base import LEGAL_ARTICLES, SYLLOGISM_RULES

        # Trova la norma corrispondente
        art = next((a for a in LEGAL_ARTICLES if a["id"] == article_ref), None)
        rule = next((r for r in SYLLOGISM_RULES if r["article_ref"] == article_ref), None)

        p1 = (art["text"] if art else
              f"Le clausole che determinano uno squilibrio a carico del consumatore "
              f"sono vessatorie ai sensi dell'art. 33 D.Lgs. 206/2005.")

        clause_short = clause_text[:100].replace("\n", " ") + "…"
        p2 = f"La clausola in esame prevede: «{clause_short}»"

        if is_unfair:
            conclusion = (
                f"La clausola presenta carattere vessatorio rientrando nella categoria "
                f"'{category}' — {article_ref.upper().replace('_', ' ')}."
            )
        else:
            conclusion = (
                "La clausola non presenta profili di vessatorietà "
                "ai sensi degli artt. 33-38 D.Lgs. 206/2005."
            )

        return p1, p2, conclusion
