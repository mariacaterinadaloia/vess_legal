"""
Integrazione con Ollama per l'analisi LLM delle clausole.
Usa il modello locale configurato (es. llama3, mistral, phi3).
"""

import json
import logging
import re
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)


class LLMAnalyzer:
    """
    Interfaccia verso Ollama per:
    - Valutazione sillogistica di una clausola
    - Estrazione di keywords e articoli rilevanti
    - Generazione del ragionamento step-by-step
    """

    # Prompt di sistema per il ruolo di esperto legale
    SYSTEM_PROMPT = """Sei un esperto di diritto contrattuale italiano, specializzato in
clausole vessatorie ai sensi del Codice del Consumo (D.Lgs. 206/2005).
Il tuo compito è analizzare clausole contrattuali e determinare se siano
vessatorie ai sensi degli articoli 33-38 del Codice del Consumo.

Devi rispondere ESCLUSIVAMENTE in formato JSON valido, senza testo aggiuntivo,
senza markdown, senza backtick. Il JSON deve seguire esattamente lo schema fornito.

Principi del ragionamento sillogistico che applichi:
- P1 (Premessa Maggiore): la norma di legge applicabile
- P2 (Premessa Minore): i fatti specifici della clausola
- C (Conclusione): il giudizio sulla clausola
"""

    def __init__(
        self,
        model: str = "llama3.2:8b",           # cambia con il tuo modello Ollama
        base_url: str = "http://172.16.16.206:11434",
        temperature: float = 0.1,           # bassa per risposte deterministiche
        max_tokens: int = 2048,
        timeout: int = 120,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self._available = None

    def is_available(self) -> bool:
        """Controlla se Ollama è raggiungibile e il modello è disponibile."""
        if self._available is not None:
            return self._available
        try:
            import requests
            resp = requests.get(f"{self.base_url}/api/tags", timeout=5)
            models = [m["name"] for m in resp.json().get("models", [])]
            # Controlla se il modello (anche senza tag :latest) è presente
            base_model = self.model.split(":")[0]
            self._available = any(base_model in m for m in models)
            if not self._available:
                logger.warning(
                    f"Modello '{self.model}' non trovato in Ollama. "
                    f"Modelli disponibili: {models}"
                )
        except Exception as e:
            logger.error(f"Ollama non raggiungibile ({self.base_url}): {e}")
            self._available = False
        return self._available

    def _chat(self, messages: List[Dict[str, str]]) -> Optional[str]:
        """Esegue una chiamata all'API chat di Ollama."""
        try:
            import requests
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": self.temperature,
                    "num_predict": self.max_tokens,
                }
            }
            resp = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout
            )
            resp.raise_for_status()
            return resp.json()["message"]["content"]
        except Exception as e:
            logger.error(f"Errore chiamata Ollama: {e}")
            return None

    def _safe_json(self, raw: str) -> Optional[Dict[str, Any]]:
        """Estrae e parsa JSON da una risposta LLM potenzialmente sporca."""
        if raw is None:
            return None
        # Rimuovi markdown code fences
        raw = re.sub(r"```(?:json)?", "", raw).strip("`").strip()
        # Trova il primo blocco JSON
        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError as e:
                logger.warning(f"JSON non valido nella risposta LLM: {e}")
        return None

    # ------------------------------------------------------------------
    # API pubblica
    # ------------------------------------------------------------------

    def evaluate_clause_syllogistically(
        self,
        clause_text: str,
        existing_findings: str = "",
        legal_context: str = ""
    ) -> Optional[Dict[str, Any]]:
        """
        Chiede all'LLM di analizzare la clausola con il metodo sillogistico.
        Ritorna un dict strutturato con i passi del ragionamento.

        Schema di risposta atteso:
        {
          "is_unfair": bool,
          "overall_assessment": "string",
          "syllogistic_steps": [
            {
              "rule_name": "string",
              "article_ref": "string (es. art33_co2_e)",
              "major_premise": "string (la norma)",
              "minor_premise": "string (il fatto della clausola)",
              "conclusion": "string",
              "severity": "bassa|media|alta|molto_alta",
              "confidence": float (0.0-1.0)
            }
          ],
          "keywords": ["keyword1", ...],
          "recommendation": "string"
        }
        """
        if not self.is_available():
            return None

        user_prompt = f"""Analizza la seguente clausola contrattuale e determina se è vessatoria.

CLAUSOLA DA ANALIZZARE:
{clause_text}

CONTESTO (analisi preliminare già effettuata):
{existing_findings if existing_findings else "Nessuna analisi preliminare."}

{f"CONTESTO LEGALE RECUPERATO (GraphRAG):{chr(10)}{legal_context}" if legal_context else ""}

Rispondi con un oggetto JSON che segue ESATTAMENTE questo schema:
{{
  "is_unfair": true/false,
  "overall_assessment": "breve valutazione complessiva (1-2 frasi)",
  "syllogistic_steps": [
    {{
      "rule_name": "nome della regola applicata",
      "article_ref": "riferimento articolo es. art33_co2_e",
      "major_premise": "la norma di legge applicabile (P1)",
      "minor_premise": "i fatti specifici della clausola (P2)",
      "conclusion": "il giudizio logico derivato (C)",
      "severity": "bassa|media|alta|molto_alta",
      "confidence": 0.85
    }}
  ],
  "keywords": ["keyword1", "keyword2"],
  "recommendation": "raccomandazione per il consumatore"
}}

Se non ci sono profili di vessatorietà, restituisci is_unfair: false con syllogistic_steps vuoto."""

        messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ]

        raw = self._chat(messages)
        result = self._safe_json(raw)

        if result is None:
            logger.warning("LLM non ha prodotto JSON valido, uso fallback.")
            return self._fallback_analysis(clause_text)

        return result

    def extract_keywords_and_articles(self, clause_text: str) -> Optional[Dict[str, Any]]:
        """
        Estrae keywords legali e articoli rilevanti dalla clausola.
        Usato per il nodo 'Ragionamento: Articoli, Keywords e Steps' del diagramma.
        """
        if not self.is_available():
            return None

        user_prompt = f"""Analizza la seguente clausola contrattuale ed estrai:
1. Le keywords legali più significative
2. Gli articoli del Codice del Consumo potenzialmente applicabili
3. I passi logici del ragionamento giuridico

CLAUSOLA:
{clause_text}

Rispondi SOLO con JSON:
{{
  "keywords": ["parola1", "parola2"],
  "articles": ["Art. 33 co. 2 lett. e", "Art. 36"],
  "reasoning_steps": [
    "Step 1: identifica il tipo di clausola",
    "Step 2: verifica se crea squilibrio",
    "Step 3: confronta con la lista grigia art. 33 co. 2"
  ]
}}"""

        messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ]

        raw = self._chat(messages)
        return self._safe_json(raw)

    def generate_summary_report(
        self, analyses: List[Dict[str, Any]], contract_name: str = "Contratto"
    ) -> str:
        """
        Genera un report sintetico sull'intero contratto.
        """
        if not self.is_available():
            return "LLM non disponibile per il report finale."

        unfair_clauses = [a for a in analyses if a.get("is_unfair")]
        summary_data = json.dumps({
            "contract": contract_name,
            "total_clauses": len(analyses),
            "unfair_clauses": len(unfair_clauses),
            "details": [
                {
                    "clause_id": a.get("clause_id"),
                    "severity": a.get("overall_severity"),
                    "summary": a.get("summary", "")[:200]
                }
                for a in unfair_clauses[:10]
            ]
        }, ensure_ascii=False, indent=2)

        user_prompt = f"""Basandoti sui seguenti risultati dell'analisi automatica, 
scrivi un report professionale in italiano (massimo 300 parole) che:
1. Riassume la situazione complessiva del contratto
2. Evidenzia le clausole più problematiche
3. Fornisce raccomandazioni pratiche per il consumatore

DATI ANALISI:
{summary_data}

Rispondi con testo libero (non JSON), in italiano, tono professionale ma chiaro."""

        messages = [
            {"role": "system", "content": "Sei un avvocato esperto in diritto del consumo italiano."},
            {"role": "user", "content": user_prompt}
        ]

        return self._chat(messages) or "Impossibile generare il report finale."

    def _fallback_analysis(self, clause_text: str) -> Dict[str, Any]:
        """Analisi di fallback senza LLM (solo keyword matching base)."""
        RISK_KEYWORDS = [
            "esclude responsabilità", "non risponde", "penale", "unilateralmente",
            "foro esclusivo", "proroga automatica", "può modificare"
        ]
        found = [kw for kw in RISK_KEYWORDS if kw.lower() in clause_text.lower()]
        is_unfair = len(found) > 0

        return {
            "is_unfair": is_unfair,
            "overall_assessment": (
                f"Analisi fallback (LLM non disponibile). "
                f"{'Possibili profili di rischio: ' + ', '.join(found) if found else 'Nessun profilo critico.'}"
            ),
            "syllogistic_steps": [],
            "keywords": found,
            "recommendation": (
                "⚠️ Analisi parziale (solo keyword scan). Esegui con LLM attivo per valutazione completa."
                if not is_unfair else
                "⚠️ Rilevati potenziali indicatori di vessatorietà. Consulta un legale."
            )
        }
