# Dataset Builder — Clausole Vessatorie

Costruisce un dataset annotato di clausole contrattuali per l'analisi
automatica della vessatorietà ai sensi del Codice del Consumo italiano.

## Fonti

| Fonte | Tipo | Volume stimato | Label | Lingua |
|-------|------|----------------|-------|--------|
| **AGCM** | Provvedimenti ufficiali | ~500 clausole | Certo (1.0) | IT |
| **EUR-Lex / CGUE** | Sentenze CGUE dir. 93/13 | ~200 clausole | Alto (0.9) | IT |
| **CLiC Unfair Terms** | Dataset accademico | ~9.000 clausole | Alto (0.85) | EN→IT |
| **Giurisprudenza IT** | Massime Cassazione | ~100 clausole | Alto (0.9) | IT |
| **Sintetico (LLM)** | Augmentation + template | ~2.000 clausole | Medio (0.7-0.8) | IT |

## Struttura

```
dataset_builder/
├── build_dataset.py            # Orchestratore principale (CLI)
├── dataset_parser.py           # Parser + DatasetEntry strutturati
├── augmentation.py             # Data augmentation via Ollama
├── requirements_dataset.txt
├── scrapers/
│   ├── agcm_scraper.py         # Scraper AGCM
│   └── secondary_scrapers.py   # EUR-Lex, CLiC, giurisprudenza IT
└── data/                       # (creata automaticamente)
    ├── raw/                    # PDF/HTML scaricati
    │   ├── agcm/
    │   ├── eurlex/
    │   └── clic/
    ├── processed/
    │   └── entries.jsonl       # Tutti gli esempi dopo il parsing
    └── splits/
        ├── train.jsonl         # 80% (reali + sintetici)
        ├── val.jsonl           # 10%
        ├── test.jsonl          # 10% (SOLO esempi reali)
        ├── train_instruct.jsonl  # Formato instruction-tuning
        ├── val_instruct.jsonl
        ├── test_instruct.jsonl
        └── dataset_stats.json  # Statistiche
```

## Installazione

```bash
# Dipendenze del progetto principale
pip install -r ../contract_analyzer/requirements.txt

# Dipendenze aggiuntive per il dataset builder
pip install -r requirements_dataset.txt
```

## Utilizzo

### Pipeline completa (scraping + augmentation)
```bash
python build_dataset.py
```

### Solo augmentation (dataset già scaricato)
```bash
python build_dataset.py --skip-scraping
```

### Senza LLM (solo scraping + parsing)
```bash
python build_dataset.py --no-llm
```

### Statistiche del dataset esistente
```bash
python build_dataset.py --stats
```

### Tutte le opzioni
```bash
python build_dataset.py --help
```

## Formato DatasetEntry (JSONL)

Ogni riga di `train.jsonl` contiene:

```json
{
  "id": "agcm_PS12345_001",
  "source": "agcm",
  "language": "it",
  "clause": "Il fornitore declina ogni responsabilità per danni...",
  "label": {
    "is_unfair": true,
    "confidence": 0.95,
    "severity": "molto_alta",
    "category": "esclusione_responsabilita",
    "article_refs": ["art33_co2_a", "art36"]
  },
  "syllogism": {
    "major_premise": "Le clausole che escludono la responsabilità del professionista...",
    "minor_premise": "La clausola prevede: «Il fornitore declina ogni responsabilità...»",
    "conclusion": "Clausola NULLA e VESSATORIA ai sensi art. 33 co. 2 lett. a"
  },
  "keywords": ["responsabilità", "esclusione"],
  "source_meta": {
    "id": "PS12345",
    "title": "Provvedimento AGCM ...",
    "date": "2023-06-15",
    "url": "https://www.agcm.it/..."
  }
}
```

## Formato instruction-tuning (`train_instruct.jsonl`)

Per il fine-tuning di Ollama (formato Alpaca):

```json
{
  "instruction": "Sei un esperto di diritto del consumo italiano. Analizza la clausola e determina se è vessatoria.",
  "input": "Il fornitore declina ogni responsabilità per danni...",
  "output": "{\"is_unfair\": true, \"severity\": \"molto_alta\", ...}"
}
```

### Come fare il fine-tuning con Ollama

```bash
# 1. Crea un Modelfile
cat > Modelfile << 'EOF'
FROM llama3.2
SYSTEM "Sei un esperto di diritto del consumo italiano specializzato in clausole vessatorie."
EOF

# 2. Crea il modello base
ollama create clausole-base -f Modelfile

# 3. Fine-tuning (richiede llama.cpp o un framework di training)
# Il dataset train_instruct.jsonl è compatibile con:
# - Unsloth (consigliato per GPU consumer): https://github.com/unslothai/unsloth
# - LLaMA-Factory: https://github.com/hiyouga/LLaMA-Factory
# - Axolotl: https://github.com/OpenAccess-AI-Collective/axolotl
```

## Aggiungere nuove fonti

Crea un nuovo scraper in `scrapers/` che produce oggetti `RawDecision`,
poi aggiungi la chiamata in `build_dataset.py` nella fase di scraping.

Il `DecisionParser` tenterà automaticamente di estrarre clausole e giudizi
usando il parser generico (`_parse_generic`).

## Note etiche e legali

- I provvedimenti AGCM sono atti pubblici liberamente accessibili.
- Le sentenze CGUE su EUR-Lex sono pubbliche per legge (art. 52 Carta UE).
- Il dataset CLiC è rilasciato per ricerca accademica.
- I dati sintetici generati dall'LLM non hanno valore giuridico.
- **Questo strumento è solo per ricerca. Non sostituisce consulenza legale.**
