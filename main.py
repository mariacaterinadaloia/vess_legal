"""
Pipeline principale: analisi clausole vessatorie.

Flusso:
  Contratto (testo) → ClauseExtractor → [Clausole]
       ↓
  VectorStore (GraphRAG) ←→ SyllogismEngine ←→ LLMAnalyzer (Ollama)
       ↓
  Report finale con giudizi di vessatorietà

Utilizzo:
  python main.py --contract contratto.txt --model llama3.2
  python main.py --demo
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("pipeline")

# ---------------------------------------------------------------------------
# Contratto demo per testing senza file esterno
# ---------------------------------------------------------------------------

DEMO_CONTRACT = """
CONTRATTO DI ABBONAMENTO SERVIZI DIGITALI

Art. 1 - Oggetto del contratto
Il presente contratto regola la fornitura del servizio di streaming musicale
"MusicMax" da parte di MusicCorp S.r.l. al consumatore.

Art. 2 - Esclusione di responsabilità
Il fornitore declina ogni responsabilità per eventuali danni diretti, indiretti,
o consequenziali derivanti dall'utilizzo o dall'impossibilità di utilizzo del
servizio, inclusi danni alla persona o alle attrezzature dell'utente.

Art. 3 - Penale per recesso anticipato
In caso di recesso anticipato dal contratto da parte dell'utente prima della
scadenza del periodo minimo di 24 mesi, questi sarà tenuto a corrispondere
una penale pari al 80% dei canoni residui fino alla scadenza naturale.

Art. 4 - Recesso del fornitore
MusicCorp S.r.l. si riserva il diritto di recedere dal contratto in qualsiasi
momento, con un preavviso di 24 ore, senza che l'utente abbia diritto ad
alcun risarcimento per le somme già versate.

Art. 5 - Modifica unilaterale delle condizioni
Il fornitore si riserva il diritto di modificare unilateralmente le condizioni
del presente contratto, le tariffe e le caratteristiche del servizio a propria
discrezione, senza necessità di comunicazione preventiva all'utente.

Art. 6 - Proroga automatica
Il contratto si rinnova automaticamente di anno in anno. L'utente che non
intenda rinnovarlo deve comunicare la disdetta via raccomandata entro e non
oltre 120 giorni prima della scadenza. In mancanza, il contratto si intende
tacitamente rinnovato per un ulteriore anno.

Art. 7 - Foro competente
Per qualsiasi controversia relativa al presente contratto sarà competente
esclusivamente il Tribunale di Milano, con esclusione di ogni altro foro,
anche se concorrente.

Art. 8 - Variazione del prezzo
Il prezzo del servizio potrà essere aumentato dal fornitore una volta per anno
solare nella misura del 20%, senza che l'utente abbia diritto di recedere dal
contratto per tale motivo.

Art. 9 - Limitazione azioni dell'utente
L'utente rinuncia irrevocabilmente ad intraprendere qualsiasi azione legale,
individuale o collettiva, nei confronti di MusicCorp S.r.l. per inadempimenti
contrattuali di lieve entità (valore inferiore a € 500).

Art. 10 - Pagamento
Il canone mensile di € 14,99 dovrà essere corrisposto tramite addebito
automatico sulla carta di credito indicata al momento della registrazione.
Il fornitore garantisce la sicurezza dei dati di pagamento ai sensi del GDPR.
"""


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

class ContractAnalysisPipeline:
    def __init__(
        self,
        ollama_model: str = "llama3.2",
        ollama_url: str = "http://172.16.16.206:11434",
        chroma_dir: str = "./chroma_db",
        use_ollama_embeddings: bool = True,
        use_llm: bool = True,
    ):
        self.ollama_model = ollama_model
        self.ollama_url = ollama_url
        self.chroma_dir = chroma_dir
        self.use_ollama_embeddings = use_ollama_embeddings
        self.use_llm = use_llm

        # Componenti (inizializzati in setup())
        self.extractor = None
        self.vector_store = None
        self.llm_analyzer = None
        self.syllogism_engine = None

    def setup(self) -> None:
        """Inizializza tutti i componenti della pipeline."""
        logger.info("🔧 Inizializzazione pipeline...")

        # 1. Clause extractor (sempre disponibile)
        from clause_extractor import ClauseExtractor
        self.extractor = ClauseExtractor()
        logger.info("✓ ClauseExtractor pronto")

        # 2. LLM Analyzer (Ollama)
        if self.use_llm:
            from llm_analyzer import LLMAnalyzer
            self.llm_analyzer = LLMAnalyzer(
                model=self.ollama_model,
                base_url=self.ollama_url,
            )
            if self.llm_analyzer.is_available():
                logger.info(f"✓ Ollama LLM disponibile: {self.ollama_model}")
            else:
                logger.warning(f"⚠ Ollama non disponibile. Analisi senza LLM.")
                self.llm_analyzer = None

        # 3. Vector Store (ChromaDB + GraphRAG)
        try:
            from vector_store import build_and_populate_store
            self.vector_store = build_and_populate_store(
                persist_directory=self.chroma_dir,
                use_ollama=self.use_ollama_embeddings and self.llm_analyzer is not None,
                ollama_url=self.ollama_url
            )
            stats = self.vector_store.stats()
            logger.info(f"✓ VectorStore (ChromaDB) pronto: {stats}")
        except Exception as e:
            logger.warning(f"⚠ VectorStore non disponibile ({e}). Analisi senza GraphRAG.")
            self.vector_store = None

        # 4. Syllogism Engine
        from syllogism_engine import SyllogismEngine
        self.syllogism_engine = SyllogismEngine(
            vector_store=self.vector_store,
            llm_analyzer=self.llm_analyzer,
        )
        logger.info("✓ SyllogismEngine pronto")
        logger.info("🚀 Pipeline inizializzata.")

    def run(self, contract_text: str, contract_name: str = "Contratto") -> dict:
        """
        Esegue l'intera pipeline su un testo contrattuale.
        Ritorna il report completo come dict.
        """
        if self.extractor is None:
            raise RuntimeError("Pipeline non inizializzata. Chiama setup() prima.")

        # ----------------------------------------------------------------
        # Fase 1: Estrazione clausole (regex)
        # ----------------------------------------------------------------
        logger.info("📄 Fase 1: Estrazione clausole...")
        clauses = self.extractor.extract(contract_text)
        logger.info(f"  → {len(clauses)} clausole estratte")
        print(self.extractor.get_summary(clauses))

        if not clauses:
            return {"error": "Nessuna clausola estratta dal contratto."}

        # ----------------------------------------------------------------
        # Fase 2 + 3: Analisi sillogistica (GraphRAG + LLM)
        # ----------------------------------------------------------------
        logger.info("⚖️  Fase 2-3: Analisi sillogistica...")
        analyses = []

        for clause in clauses:
            logger.info(f"  Analizzo Art. {clause.article_number} (id={clause.id})…")

            # Ottieni contesto legale dal GraphRAG (per l'LLM)
            legal_context = ""
            if self.vector_store:
                articles = self.vector_store.retrieve_relevant_articles(
                    clause.text, n_results=3
                )
                legal_context = "\n".join(
                    f"- {a['title']}: {a['text'][:200]}…"
                    for a in articles if a["relevance_score"] > 0.2
                )

            # Analisi sillogistica
            analysis = self.syllogism_engine.analyze(clause.id, clause.text)

            # Aggiungi contesto legale al report
            analysis.metadata = {
                "article_number": clause.article_number,
                "legal_context_retrieved": legal_context[:500]
            }

            analyses.append(analysis)

            # Stampa report clausola
            print(self.syllogism_engine.format_report(analysis))

        # ----------------------------------------------------------------
        # Fase 4: Report finale
        # ----------------------------------------------------------------
        logger.info("📊 Fase 4: Generazione report finale...")

        unfair = [a for a in analyses if a.is_unfair]
        severity_counts = {}
        for a in unfair:
            sev = a.overall_severity.value
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        # Report LLM sull'intero contratto (se disponibile)
        llm_summary = ""
        if self.llm_analyzer:
            analyses_dicts = [
                {
                    "clause_id": a.clause_id,
                    "is_unfair": a.is_unfair,
                    "overall_severity": a.overall_severity.value,
                    "summary": a.summary,
                }
                for a in analyses
            ]
            llm_summary = self.llm_analyzer.generate_summary_report(
                analyses_dicts, contract_name
            )

        # Risultato finale strutturato
        result = {
            "contract_name": contract_name,
            "total_clauses": len(clauses),
            "unfair_clauses_count": len(unfair),
            "severity_breakdown": severity_counts,
            "overall_risk": self._overall_risk(unfair, len(clauses)),
            "unfair_clauses": [
                {
                    "clause_id": a.clause_id,
                    "clause_preview": a.clause_text[:150] + "…",
                    "severity": a.overall_severity.value,
                    "confidence": a.confidence,
                    "summary": a.summary,
                    "recommendation": a.recommendation,
                }
                for a in unfair
            ],
            "llm_final_report": llm_summary,
        }

        self._print_final_report(result)
        return result

    def _overall_risk(self, unfair_analyses, total: int) -> str:
        """Calcola il livello di rischio complessivo del contratto."""
        if total == 0:
            return "non_valutabile"
        ratio = len(unfair_analyses) / total
        max_sev = max(
            (a.overall_severity for a in unfair_analyses),
            key=lambda s: ["nessuna", "bassa", "media", "alta", "molto_alta"].index(s.value),
            default=None
        )

        if ratio > 0.4 or (max_sev and max_sev.value == "molto_alta"):
            return "🔴 ALTO"
        elif ratio > 0.2 or (max_sev and max_sev.value == "alta"):
            return "🟠 MEDIO-ALTO"
        elif ratio > 0:
            return "🟡 MEDIO"
        else:
            return "🟢 BASSO"

    def _print_final_report(self, result: dict) -> None:
        """Stampa il report finale in console."""
        print("\n" + "=" * 65)
        print("REPORT FINALE — ANALISI CONTRATTO")
        print("=" * 65)
        print(f"Contratto: {result['contract_name']}")
        print(f"Clausole totali: {result['total_clauses']}")
        print(f"Clausole vessatorie: {result['unfair_clauses_count']}")
        print(f"Severità: {result['severity_breakdown']}")
        print(f"Rischio complessivo: {result['overall_risk']}")

        if result["llm_final_report"]:
            print("\n--- VALUTAZIONE LLM ---")
            print(result["llm_final_report"])

        print("=" * 65)


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Analizzatore di clausole vessatorie — Codice del Consumo"
    )
    parser.add_argument("--contract", type=str, help="Percorso al file .txt del contratto")
    parser.add_argument("--demo", action="store_true", help="Usa il contratto demo interno")
    parser.add_argument("--model", type=str, default="llama3.2", help="Modello Ollama (default: llama3.2)")
    parser.add_argument("--ollama-url", type=str, default="http://172.16.16.206:11434")
    parser.add_argument("--chroma-dir", type=str, default="./chroma_db")
    parser.add_argument("--no-llm", action="store_true", help="Disabilita analisi LLM (solo regex + regole)")
    parser.add_argument("--no-ollama-embeddings", action="store_true",
                        help="Usa sentence-transformers invece di Ollama per gli embedding")
    parser.add_argument("--output-json", type=str, help="Salva il risultato in JSON")
    args = parser.parse_args()

    if not args.demo and not args.contract:
        parser.print_help()
        print("\nEsempio: python main.py --demo")
        print("         python main.py --contract mio_contratto.txt --model mistral")
        sys.exit(1)

    # Carica il testo del contratto
    if args.demo:
        contract_text = DEMO_CONTRACT
        contract_name = "Contratto Demo MusicMax"
        logger.info("Usando contratto demo interno.")
    else:
        path = Path(args.contract)
        if not path.exists():
            logger.error(f"File non trovato: {path}")
            sys.exit(1)
        contract_text = path.read_text(encoding="utf-8")
        contract_name = path.stem

    # Inizializza e avvia pipeline
    pipeline = ContractAnalysisPipeline(
        ollama_model=args.model,
        ollama_url=args.ollama_url,
        chroma_dir=args.chroma_dir,
        use_ollama_embeddings=not args.no_ollama_embeddings,
        use_llm=not args.no_llm,
    )
    pipeline.setup()
    result = pipeline.run(contract_text, contract_name)

    # Salva JSON se richiesto
    if args.output_json:
        out_path = Path(args.output_json)
        out_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        logger.info(f"Risultato salvato in: {out_path}")


if __name__ == "__main__":
    main()
