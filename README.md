# Analizzatore Clausole Vessatorie

Pipeline end-to-end per l'analisi automatica di clausole contrattuali
potenzialmente vessatorie ai sensi del **Codice del Consumo** (D.Lgs. 206/2005,
artt. 33-38).

## Architettura

```
Contratto (txt)
     │
     ▼  regex
 Clausole  ──────────────────────────► SyllogismEngine
     │                                      │   ▲
     │                                      │   │ GraphRAG
     │                              LLM ◄───┘   │ (retrieval)
     │                           (Ollama)        │
     │                              │       VectorStore
     │                              │       (ChromaDB)
     ▼                              ▼
Ragionamento sillogistico ──► Giudizio: è vessatoria?
(Articoli + Keywords + Steps)
```

## Prerequisiti

### 1. Ollama installato e in esecuzione
```bash
# Installa Ollama da https://ollama.com
ollama serve

# Scarica un modello (scegli uno)
ollama pull llama3.2          # consigliato (2-3 GB)
ollama pull mistral           # alternativa leggera
ollama pull phi3              # molto leggero (<2 GB)

# Modello per embedding (GraphRAG)
ollama pull nomic-embed-text  # embedding multilingue
```

### 2. Dipendenze Python
```bash
pip install -r requirements.txt
```

## Utilizzo

### Contratto demo (per testare subito)
```bash
python main.py --demo
```

### Analisi di un contratto reale
```bash
python main.py --contract mio_contratto.txt
```

### Opzioni avanzate
```bash
# Scegli il modello Ollama
python main.py --demo --model mistral

# Senza analisi LLM (solo regex + regole — più veloce)
python main.py --demo --no-llm

# Salva il report in JSON
python main.py --contract contratto.txt --output-json risultato.json

# Usa sentence-transformers invece di Ollama per gli embedding
python main.py --demo --no-ollama-embeddings

# Tutti i parametri
python main.py --help
```

## Struttura del progetto

```
contract_analyzer/
├── main.py                  # Pipeline principale + entrypoint CLI
├── clause_extractor.py      # Estrazione clausole con regex
├── vector_store.py          # ChromaDB + embedding (GraphRAG)
├── syllogism_engine.py      # Motore sillogistico (P1 + P2 → C)
├── llm_analyzer.py          # Integrazione Ollama
├── legal_knowledge_base.py  # Articoli Cod. Consumo + regole sillogistiche
├── requirements.txt
└── README.md
```

## Il motore sillogistico

Per ogni clausola viene applicato il ragionamento classico:

| Ruolo | Contenuto | Fonte |
|-------|-----------|-------|
| **P1** Premessa Maggiore | La norma di legge (es. art. 33 co. 2 lett. e) | `legal_knowledge_base.py` |
| **P2** Premessa Minore | I fatti specifici della clausola analizzata | Estratti da regex + LLM |
| **C** Conclusione | La clausola è/non è presumibilmente vessatoria | Motore + LLM |

Il sistema usa **tre canali** in parallelo:
1. **Keyword scan** (deterministico, veloce) — trigger diretti da pattern
2. **Retrieval semantico** (ChromaDB / GraphRAG) — cerca regole simili per embedding
3. **LLM Ollama** (ragionamento profondo) — formula P2 e valuta C

## Personalizzazione

### Aggiungere nuove regole sillogistiche
In `legal_knowledge_base.py`, aggiungi un elemento a `SYLLOGISM_RULES`:
```python
{
    "id": "syl_009",
    "name": "Mia nuova regola",
    "major_premise": "Le clausole che... sono vessatorie (art. X).",
    "trigger_keywords": ["parola chiave", "altro trigger"],
    "conclusion_template": "La clausola '{clause_text_short}' ... → VESSATORIA.",
    "severity": "alta",            # bassa | media | alta | molto_alta
    "article_ref": "art33_co2_x"
}
```
Poi riesegui con `--demo` per reindicizzare il vector store.

### Cambiare modello Ollama
```bash
python main.py --contract contratto.txt --model gemma2
```

## Output

L'analisi produce:
- **Per ogni clausola**: giudizio, confidenza, severity, passi sillogistici
- **Report finale**: rischio complessivo del contratto, riepilogo LLM

Esempio di output per una clausola problematica:
```
=================================================================
ANALISI CLAUSOLA #2
=================================================================
Testo: Il fornitore declina ogni responsabilità per eventuali danni...

GIUDIZIO: 🔴 PRESUMIBILMENTE VESSATORIA
Confidenza: 78%
Severity: MOLTO_ALTA

Keyword trovate: declina ogni responsabilità
Articoli rilevanti: Art. 33 co. 2 lett. a - Esclusione responsabilità

RAGIONAMENTO SILLOGISTICO:
1. Esclusione responsabilità [keyword]
   P1 (legge): Le clausole che escludono o limitano la responsabilità del
               professionista per danni alla persona sono nulle (art. 33 co. 2 lett. a).
   P2 (fatto): La clausola contiene: 'declina ogni responsabilità'. Testo: «...»
   C:  La clausola è NULLA e VESSATORIA ai sensi dell'art. 33 co. 2 lett. a.

RACCOMANDAZIONE:
⚠️  La clausola presenta profili di vessatorietà. Potrebbe essere NULLA
    ai sensi dell'art. 36. Si consiglia consulenza legale.
```

## Note legali

Questo strumento è un ausilio automatico per l'analisi preliminare.
**Non sostituisce la consulenza di un avvocato.**
La valutazione definitiva della vessatorietà richiede sempre una verifica
professionale e considerazione del contesto specifico del contratto.
