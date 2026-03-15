"""
Data Augmentation: genera varianti sintetiche delle clausole reali usando Ollama.

Tecniche:
  1. Parafrasi: riscrive la clausola mantenendo il significato e il profilo di rischio
  2. Variazione stilistica: modifica il tono (legale formale, colloquiale, ecc.)
  3. Contaminazione: genera clausole apparentemente innocue che nascondono profili critici
  4. Clausole fair: genera controesempi corretti per bilanciare il dataset
  5. Traduzione: traduce le clausole CLiC dall'inglese all'italiano

Output: nuovi DatasetEntry con source="synthetic"
"""

import json
import logging
import random
from typing import List, Optional, Dict
from dataclasses import replace

logger = logging.getLogger(__name__)


class DataAugmentor:
    """
    Genera nuovi esempi a partire dal dataset reale usando Ollama.
    Bilancia le classi e aumenta la diversità del dataset.
    """

    def __init__(
        self,
        ollama_model: str = "mistral:latest",
        ollama_url: str = "http://172.16.16.206:11434",
        augmentation_factor: int = 3,    # quante varianti per clausola
        temperature: float = 0.7,        # più alta = più diversità
    ):
        self.model = ollama_model
        self.base_url = ollama_url.rstrip("/")
        self.factor = augmentation_factor
        self.temperature = temperature

    def augment_dataset(self, entries: List, max_entries: int = 500) -> List:
        """
        Aumenta il dataset generando varianti delle clausole reali.
        
        Strategia:
        - Aumenta le clausole unfair con parafrasi diverse
        - Genera clausole fair corrispondenti (controesempi)
        - Traduce le clausole inglesi CLiC in italiano
        """
        from dataset_parser import DatasetEntry

        unfair = [e for e in entries if e.is_unfair and e.language == "it"]
        fair = [e for e in entries if not e.is_unfair and e.language == "it"]
        english = [e for e in entries if e.language == "en"]

        augmented = []
        counter = 0

        # 1. Parafrasi clausole unfair (mantieni il profilo di rischio)
        sample_unfair = unfair[:min(len(unfair), max_entries // 3)]
        for entry in sample_unfair:
            if counter >= max_entries:
                break
            variants = self._paraphrase_unfair(entry)
            augmented.extend(variants)
            counter += len(variants)
            logger.debug(f"Parafrasi: +{len(variants)} per {entry.entry_id}")

        # 2. Genera clausole fair (bilanciamento classi)
        n_fair_needed = max(0, len(unfair) - len(fair))
        if n_fair_needed > 0:
            fair_samples = self._generate_fair_clauses(
                unfair[:min(len(unfair), n_fair_needed)],
                n_needed=n_fair_needed
            )
            augmented.extend(fair_samples)
            logger.info(f"Generate {len(fair_samples)} clausole fair per bilanciamento.")

        # 3. Traduzione clausole inglesi CLiC
        sample_english = english[:min(len(english), 200)]
        for entry in sample_english:
            if counter >= max_entries:
                break
            translated = self._translate_to_italian(entry)
            if translated:
                augmented.append(translated)
                counter += 1

        logger.info(f"Data augmentation completata: +{len(augmented)} esempi.")
        return augmented

    # ------------------------------------------------------------------
    # Parafrasi clausole unfair
    # ------------------------------------------------------------------

    def _paraphrase_unfair(self, entry) -> List:
        """Genera N parafrasi di una clausola vessatoria."""
        results = []

        prompt = f"""Sei un esperto di diritto contrattuale italiano.

Hai la seguente clausola contrattuale ritenuta VESSATORIA per il seguente motivo:
Categoria: {entry.unfair_category}
Articolo violato: {entry.article_refs}

CLAUSOLA ORIGINALE:
{entry.clause_text}

Genera {self.factor} riformulazioni di questa clausola che:
1. Mantengano lo stesso significato giuridico e lo stesso profilo di vessatorietà
2. Usino formulazioni diverse (più formale, più colloquiale, più tecnica, ecc.)
3. Siano plausibili in un vero contratto italiano
4. Abbiano lunghezza simile all'originale (±30%)

Rispondi SOLO con un array JSON:
[
  "Prima riformulazione della clausola...",
  "Seconda riformulazione della clausola...",
  "Terza riformulazione della clausola..."
]"""

        raw = self._call_llm(prompt)
        if not raw:
            return results

        variants = self._parse_json_array(raw)
        for i, variant_text in enumerate(variants):
            if len(variant_text.strip()) < 20:
                continue
            new_entry = replace(
                entry,
                entry_id=f"synth_para_{entry.entry_id}_{i}",
                source="synthetic",
                clause_text=variant_text.strip(),
                confidence=min(entry.confidence, 0.80),
            )
            results.append(new_entry)

        return results

    # ------------------------------------------------------------------
    # Generazione clausole fair (controesempi)
    # ------------------------------------------------------------------

    def _generate_fair_clauses(self, unfair_entries: List, n_needed: int) -> List:
        """
        Genera clausole "corrette" (non vessatorie) come controesempi.
        Partendo dalle clausole unfair, genera la versione equa equivalente.
        """
        from dataset_parser import DatasetEntry
        results = []

        for entry in unfair_entries:
            if len(results) >= n_needed:
                break

            prompt = f"""Sei un esperto di diritto contrattuale italiano.

La seguente clausola è VESSATORIA perché: {entry.unfair_category}

CLAUSOLA VESSATORIA:
{entry.clause_text}

Scrivi una versione CORRETTA e EQUA di questa clausola che:
1. Regoli lo stesso aspetto contrattuale
2. NON sia vessatoria ai sensi del Codice del Consumo
3. Rispetti l'equilibrio tra i diritti del consumatore e del professionista
4. Sia formulata in modo chiaro e comprensibile

Rispondi con la sola clausola corretta, senza spiegazioni."""

            raw = self._call_llm(prompt)
            if not raw or len(raw.strip()) < 20:
                continue

            fair_clause = raw.strip().strip('"').strip()

            results.append(DatasetEntry(
                entry_id=f"synth_fair_{entry.entry_id}",
                source="synthetic",
                language="it",
                clause_text=fair_clause,
                is_unfair=False,
                confidence=0.75,
                severity="nessuna",
                unfair_category="nessuna",
                article_refs=[],
                major_premise=(
                    "Le clausole contrattuali chiare, comprensibili e non squilibranti "
                    "sono valide ai sensi degli artt. 33-35 D.Lgs. 206/2005."
                ),
                minor_premise=f"La clausola in esame prevede: «{fair_clause[:100]}…»",
                conclusion="La clausola non presenta profili di vessatorietà.",
                source_id=entry.entry_id,
                source_title="Generato da " + entry.source_title,
                source_date=entry.source_date,
                source_url="synthetic",
                keywords=self._extract_keywords_basic(fair_clause),
            ))

        return results

    # ------------------------------------------------------------------
    # Traduzione inglese → italiano (per dataset CLiC)
    # ------------------------------------------------------------------

    def _translate_to_italian(self, entry):
        """Traduce una clausola inglese in italiano mantenendo il profilo giuridico."""
        if entry.language != "en":
            return None

        prompt = f"""Traduci la seguente clausola contrattuale dall'inglese all'italiano.
La traduzione deve essere accurata dal punto di vista giuridico e adattata
al contesto del diritto contrattuale italiano.

CLAUSOLA IN INGLESE:
{entry.clause_text}

Rispondi con la sola traduzione in italiano, senza spiegazioni."""

        raw = self._call_llm(prompt, temperature=0.2)
        if not raw or len(raw.strip()) < 20:
            return None

        translated = raw.strip().strip('"')
        return replace(
            entry,
            entry_id=f"transl_{entry.entry_id}",
            source="synthetic",
            language="it",
            clause_text=translated,
            confidence=min(entry.confidence, 0.75),
        )

    # ------------------------------------------------------------------
    # Generazione esempi da template (per profili ancora poco rappresentati)
    # ------------------------------------------------------------------

    def generate_from_templates(self, n_per_category: int = 10) -> List:
        """
        Genera esempi sintetici per categorie sotto-rappresentate.
        Usa template specifici per ogni tipo di clausola.
        """
        from dataset_parser import DatasetEntry
        from legal_knowledge_base import SYLLOGISM_RULES

        results = []

        for rule in SYLLOGISM_RULES:
            prompt = f"""Sei un avvocato esperto di diritto del consumo italiano.

Genera {n_per_category} esempi di clausole contrattuali che rientrano nella seguente
categoria di clausole VESSATORIE:

Categoria: {rule['name']}
Norma violata: {rule['major_premise']}
Parole chiave tipiche: {', '.join(rule.get('trigger_keywords', [])[:5])}

Le clausole devono:
- Essere plausibili in contratti reali italiani (servizi digitali, abbonamenti, locazioni, ecc.)
- Variare per settore (telecomunicazioni, e-commerce, banche, assicurazioni, ecc.)
- Avere lunghezza realistica (50-300 caratteri)

Rispondi SOLO con un array JSON di {n_per_category} stringhe:
["Clausola 1...", "Clausola 2...", ...]"""

            raw = self._call_llm(prompt, temperature=0.8)
            if not raw:
                continue

            clauses = self._parse_json_array(raw)
            for i, clause_text in enumerate(clauses):
                if len(clause_text.strip()) < 20:
                    continue
                results.append(DatasetEntry(
                    entry_id=f"template_{rule['id']}_{i:03d}",
                    source="synthetic",
                    language="it",
                    clause_text=clause_text.strip(),
                    is_unfair=True,
                    confidence=0.70,
                    severity=rule["severity"],
                    unfair_category=rule["name"],
                    article_refs=[rule["article_ref"]],
                    major_premise=rule["major_premise"],
                    minor_premise=f"La clausola prevede: «{clause_text[:100]}…»",
                    conclusion=rule["conclusion_template"].format(
                        clause_text_short=clause_text[:60]
                    ),
                    source_id=rule["id"],
                    source_title=f"Esempio sintetico: {rule['name']}",
                    source_date="",
                    source_url="synthetic",
                    keywords=self._extract_keywords_basic(clause_text),
                ))

            logger.info(f"Template '{rule['name']}': +{len(clauses)} esempi")

        return results

    # ------------------------------------------------------------------
    # Utilità
    # ------------------------------------------------------------------

    def _call_llm(self, prompt: str, temperature: Optional[float] = None) -> Optional[str]:
        """Chiama Ollama con il prompt dato."""
        import requests
        try:
            resp = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": temperature or self.temperature,
                        "num_predict": 1500,
                    }
                },
                timeout=120
            )
            resp.raise_for_status()
            return resp.json().get("response", "").strip()
        except Exception as e:
            logger.warning(f"Errore Ollama: {e}")
            return None

    def _parse_json_array(self, raw: str) -> List[str]:
        """Estrae un array JSON dalla risposta LLM."""
        import re
        raw = re.sub(r"```(?:json)?", "", raw).strip("`").strip()
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            try:
                result = json.loads(match.group())
                return [str(x) for x in result if x]
            except json.JSONDecodeError:
                pass
        # Fallback: una clausola per riga
        return [line.strip().strip('"').strip("'")
                for line in raw.split("\n")
                if len(line.strip()) > 20]

    def _extract_keywords_basic(self, text: str) -> List[str]:
        KEYWORDS = ["responsabilità", "penale", "recesso", "disdetta", "proroga",
                    "modifica", "foro", "arbitrato", "prezzo", "risarcimento"]
        return [kw for kw in KEYWORDS if kw.lower() in text.lower()]
