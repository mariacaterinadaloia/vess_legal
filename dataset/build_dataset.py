"""
Orchestratore del dataset builder.

Flusso completo:
  1. Scraping AGCM + EUR-Lex + CLiC
  2. Parsing → DatasetEntry strutturati
  3. Validazione + deduplicazione + bilanciamento classi
  4. Data augmentation (Ollama)
  5. Export: JSONL (training) + ChromaDB (GraphRAG)
  6. Statistiche finali

Utilizzo:
  python build_dataset.py                      # pipeline completa
  python build_dataset.py --skip-scraping      # usa dati già scaricati
  python build_dataset.py --only-augment       # solo augmentation su esistente
  python build_dataset.py --stats              # solo statistiche
"""

import argparse
import json
import logging
import random
import sys
from collections import Counter
from pathlib import Path
from typing import List

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("dataset_builder")

# Aggiungi il percorso del progetto principale
sys.path.insert(0, str(Path(__file__).parent.parent / "contract_analyzer"))

DATA_DIR = Path("./data")
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SPLITS_DIR = DATA_DIR / "splits"

for d in [RAW_DIR, PROCESSED_DIR, SPLITS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Validatore
# ---------------------------------------------------------------------------

class DatasetValidator:
    """Controlla qualità, duplicati e bilanciamento del dataset."""

    MIN_CLAUSE_LEN = 30
    MAX_CLAUSE_LEN = 1500

    def validate(self, entries: List) -> tuple[List, dict]:
        """Valida e filtra gli entry. Ritorna (validi, report)."""
        report = {
            "input": len(entries),
            "removed_too_short": 0,
            "removed_too_long": 0,
            "removed_duplicate": 0,
            "removed_low_confidence": 0,
            "valid": 0,
        }

        # 1. Filtri di base
        filtered = []
        for e in entries:
            if len(e.clause_text) < self.MIN_CLAUSE_LEN:
                report["removed_too_short"] += 1
                continue
            if len(e.clause_text) > self.MAX_CLAUSE_LEN:
                report["removed_too_long"] += 1
                continue
            if e.confidence < 0.5:
                report["removed_low_confidence"] += 1
                continue
            filtered.append(e)

        # 2. Deduplicazione (simhash-like: primi 80 caratteri normalizzati)
        seen = set()
        deduped = []
        for e in filtered:
            key = " ".join(e.clause_text[:80].lower().split())
            if key in seen:
                report["removed_duplicate"] += 1
                continue
            seen.add(key)
            deduped.append(e)

        report["valid"] = len(deduped)
        return deduped, report

    def balance_report(self, entries: List) -> dict:
        """Analizza il bilanciamento del dataset."""
        total = len(entries)
        unfair = sum(1 for e in entries if e.is_unfair)
        fair = total - unfair

        categories = Counter(e.unfair_category for e in entries if e.is_unfair)
        sources = Counter(e.source for e in entries)
        languages = Counter(e.language for e in entries)

        return {
            "total": total,
            "unfair": unfair,
            "fair": fair,
            "ratio_unfair": round(unfair / total, 3) if total > 0 else 0,
            "categories": dict(categories.most_common()),
            "sources": dict(sources.most_common()),
            "languages": dict(languages.most_common()),
        }


# ---------------------------------------------------------------------------
# Splitter train/val/test
# ---------------------------------------------------------------------------

class DatasetSplitter:
    """Suddivide il dataset in train/validation/test."""

    def __init__(self, train: float = 0.80, val: float = 0.10, test: float = 0.10):
        assert abs(train + val + test - 1.0) < 1e-6
        self.train = train
        self.val = val
        self.test = test

    def split(self, entries: List, seed: int = 42) -> dict:
        """
        Split stratificato: mantiene la proporzione unfair/fair in ogni split.
        I dati di test contengono SOLO esempi da fonti reali (no synthetic).
        """
        random.seed(seed)

        real = [e for e in entries if e.source != "synthetic"]
        synthetic = [e for e in entries if e.source == "synthetic"]

        # Stratifica per label
        real_unfair = [e for e in real if e.is_unfair]
        real_fair = [e for e in real if not e.is_unfair]
        synth_unfair = [e for e in synthetic if e.is_unfair]
        synth_fair = [e for e in synthetic if not e.is_unfair]

        for group in [real_unfair, real_fair, synth_unfair, synth_fair]:
            random.shuffle(group)

        def _split_group(group, has_test: bool = True):
            n = len(group)
            if has_test:
                n_test = max(1, int(n * self.test))
                n_val = max(1, int(n * self.val))
            else:
                n_test = 0
                n_val = max(1, int(n * (self.val / (self.train + self.val))))
            n_train = n - n_val - n_test
            return (
                group[:n_train],
                group[n_train:n_train + n_val],
                group[n_train + n_val:]
            )

        # Reali: split normale
        ru_tr, ru_va, ru_te = _split_group(real_unfair)
        rf_tr, rf_va, rf_te = _split_group(real_fair)

        # Sintetici: solo train + val
        su_tr, su_va, _ = _split_group(synth_unfair, has_test=False)
        sf_tr, sf_va, _ = _split_group(synth_fair, has_test=False)

        return {
            "train": ru_tr + rf_tr + su_tr + sf_tr,
            "val": ru_va + rf_va + su_va + sf_va,
            "test": ru_te + rf_te,  # SOLO reali
        }


# ---------------------------------------------------------------------------
# Exporter
# ---------------------------------------------------------------------------

class DatasetExporter:
    """Esporta il dataset in JSONL + aggiorna ChromaDB."""

    def __init__(self, output_dir: Path = SPLITS_DIR):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_jsonl(self, splits: dict) -> dict:
        """Esporta ogni split in un file JSONL."""
        paths = {}
        for split_name, entries in splits.items():
            path = self.output_dir / f"{split_name}.jsonl"
            with path.open("w", encoding="utf-8") as f:
                for entry in entries:
                    f.write(entry.to_jsonl() + "\n")
            paths[split_name] = str(path)
            logger.info(f"Esportato {split_name}.jsonl: {len(entries)} esempi")
        return paths

    def export_training_format(self, splits: dict) -> dict:
        """Esporta in formato instruction-tuning (per Ollama fine-tuning)."""
        paths = {}
        for split_name, entries in splits.items():
            path = self.output_dir / f"{split_name}_instruct.jsonl"
            with path.open("w", encoding="utf-8") as f:
                for entry in entries:
                    f.write(json.dumps(
                        entry.to_training_prompt(), ensure_ascii=False
                    ) + "\n")
            paths[split_name] = str(path)
            logger.info(f"Esportato {split_name}_instruct.jsonl: {len(entries)} esempi")
        return paths

    def export_to_chromadb(
        self,
        entries: List,
        chroma_dir: str = "../contract_analyzer/chroma_db",
        ollama_url: str = "http://172.16.16.206:11434"
    ) -> int:
        """
        Indicizza gli esempi reali nel ChromaDB per il GraphRAG.
        Aggiunge casi reali alla knowledge base esistente.
        """
        sys.path.insert(0, str(Path(__file__).parent.parent / "contract_analyzer"))
        from vector_store import VectorStore

        store = VectorStore(
            persist_directory=chroma_dir,
            use_ollama_embeddings=True,
            ollama_base_url=ollama_url
        )

        try:
            store.initialize()
        except Exception as e:
            logger.warning(f"ChromaDB non disponibile: {e}")
            return 0

        # Converti DatasetEntry in formato per ChromaDB
        # Usiamo una nuova collection per i casi reali
        try:
            import chromadb
            client = chromadb.PersistentClient(path=chroma_dir)
            col = client.get_or_create_collection(
                name="real_cases",
                metadata={"description": "Casi reali da AGCM, EUR-Lex, giurisprudenza"}
            )

            real_entries = [e for e in entries if e.source not in ("synthetic", "clic")]

            # Aggiungi in batch
            batch_size = 100
            added = 0
            existing = set(col.get(include=[])["ids"])

            for i in range(0, len(real_entries), batch_size):
                batch = real_entries[i:i + batch_size]
                new = [e for e in batch if e.entry_id not in existing]
                if not new:
                    continue

                col.add(
                    ids=[e.entry_id for e in new],
                    documents=[e.clause_text for e in new],
                    metadatas=[{
                        "is_unfair": str(e.is_unfair),
                        "severity": e.severity,
                        "category": e.unfair_category,
                        "article_refs": ", ".join(e.article_refs),
                        "source": e.source,
                        "source_title": e.source_title[:100],
                        "major_premise": e.major_premise[:200],
                        "conclusion": e.conclusion[:200],
                    } for e in new]
                )
                added += len(new)

            logger.info(f"Aggiunti {added} casi reali a ChromaDB 'real_cases'.")
            return added

        except Exception as e:
            logger.error(f"Errore export ChromaDB: {e}")
            return 0

    def export_stats(self, entries: List, splits: dict, report: dict) -> str:
        """Genera e salva le statistiche del dataset."""
        validator = DatasetValidator()
        balance = validator.balance_report(entries)

        stats = {
            "validation_report": report,
            "balance": balance,
            "splits": {
                name: len(split_entries)
                for name, split_entries in splits.items()
            },
        }

        stats_path = self.output_dir / "dataset_stats.json"
        stats_path.write_text(
            json.dumps(stats, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

        summary = (
            f"\n{'=' * 60}\n"
            f"DATASET STATS\n"
            f"{'=' * 60}\n"
            f"Totale esempi:     {balance['total']}\n"
            f"  Vessatorie:      {balance['unfair']} ({balance['ratio_unfair']:.0%})\n"
            f"  Non vessatorie:  {balance['fair']}\n"
            f"\nFonti:\n" +
            "".join(f"  {k}: {v}\n" for k, v in balance['sources'].items()) +
            f"\nCategorie (top 5):\n" +
            "".join(f"  {k}: {v}\n" for k, v in list(balance['categories'].items())[:5]) +
            f"\nSplit:\n" +
            "".join(f"  {k}: {v}\n" for k, v in stats['splits'].items()) +
            f"{'=' * 60}\n"
        )
        print(summary)
        return str(stats_path)


# ---------------------------------------------------------------------------
# Pipeline principale
# ---------------------------------------------------------------------------

def build_dataset(
    skip_scraping: bool = False,
    only_augment: bool = False,
    use_llm: bool = True,
    ollama_model: str = "llama3.2",
    ollama_url: str = "http://172.16.16.206:11434",
    chroma_dir: str = "../contract_analyzer/chroma_db",
    augment_factor: int = 3,
    n_template_per_cat: int = 10,
    seed: int = 42,
):
    sys.path.insert(0, str(Path(__file__).parent.parent / "contract_analyzer"))

    from scrapers.agcm_scraper import AGCMScraper
    from scrapers.secondary_scrapers import EURLexScraper, CLiCDatasetLoader
    from dataset_parser import DecisionParser

    all_entries = []

    # ----------------------------------------------------------------
    # Fase 1: Carica dati esistenti (se skip_scraping)
    # ----------------------------------------------------------------
    processed_path = PROCESSED_DIR / "entries.jsonl"

    if skip_scraping or only_augment:
        if processed_path.exists():
            logger.info(f"Carico dati esistenti da {processed_path}")
            from dataset_parser import DatasetEntry
            with processed_path.open(encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        try:
                            data = json.loads(line)
                            # Ricostruisci DatasetEntry dal JSON
                            entry = DatasetEntry(
                                entry_id=data["id"],
                                source=data["source"],
                                language=data["language"],
                                clause_text=data["clause"],
                                is_unfair=data["label"]["is_unfair"],
                                confidence=data["label"]["confidence"],
                                severity=data["label"]["severity"],
                                unfair_category=data["label"]["category"],
                                article_refs=data["label"]["article_refs"],
                                major_premise=data["syllogism"]["major_premise"],
                                minor_premise=data["syllogism"]["minor_premise"],
                                conclusion=data["syllogism"]["conclusion"],
                                source_id=data["source_meta"]["id"],
                                source_title=data["source_meta"]["title"],
                                source_date=data["source_meta"]["date"],
                                source_url=data["source_meta"]["url"],
                                keywords=data.get("keywords", []),
                            )
                            all_entries.append(entry)
                        except Exception as e:
                            logger.debug(f"Skip entry malformata: {e}")
            logger.info(f"Caricati {len(all_entries)} esempi esistenti.")
        else:
            logger.warning(f"Nessun dato esistente in {processed_path}. Avvia senza --skip-scraping.")
            if only_augment:
                sys.exit(1)

    # ----------------------------------------------------------------
    # Fase 2: Scraping (se non saltato)
    # ----------------------------------------------------------------
    if not skip_scraping and not only_augment:
        parser = DecisionParser()

        # AGCM
        logger.info("📡 Fase 1/3: Scraping AGCM...")
        agcm = AGCMScraper(output_dir=str(RAW_DIR / "agcm"))
        agcm_decisions = agcm.fetch_decisions()
        for d in agcm_decisions:
            all_entries.extend(parser.parse(d))
        logger.info(f"  AGCM: {len(agcm_decisions)} provvedimenti → {len(all_entries)} esempi")

        # EUR-Lex
        logger.info("📡 Fase 2/3: Scraping EUR-Lex...")
        eurlex = EURLexScraper(output_dir=str(RAW_DIR / "eurlex"))
        directive = eurlex.fetch_directive_text()
        if directive:
            all_entries.extend(parser.parse(directive))
        judgments = eurlex.fetch_cgue_judgments(max_results=30)
        for d in judgments:
            all_entries.extend(parser.parse(d))
        logger.info(f"  EUR-Lex: {1 + len(judgments)} documenti → {len(all_entries)} esempi tot.")

        # CLiC dataset
        logger.info("📡 Fase 3/3: Caricamento dataset CLiC...")
        clic = CLiCDatasetLoader(output_dir=str(RAW_DIR / "clic"))
        clic_decisions = clic.load()
        for d in clic_decisions:
            all_entries.extend(parser.parse(d))
        logger.info(f"  CLiC: {len(clic_decisions)} clausole → {len(all_entries)} esempi tot.")

        # Salva gli esempi grezzi
        with processed_path.open("w", encoding="utf-8") as f:
            for e in all_entries:
                f.write(e.to_jsonl() + "\n")
        logger.info(f"Salvati {len(all_entries)} esempi in {processed_path}")

    # ----------------------------------------------------------------
    # Fase 3: Data augmentation (se LLM disponibile)
    # ----------------------------------------------------------------
    if use_llm:
        logger.info("🤖 Augmentation con LLM...")
        augmentor = DataAugmentor(
            ollama_model=ollama_model,
            ollama_url=ollama_url,
            augmentation_factor=augment_factor,
        )

        # Verifica disponibilità Ollama
        try:
            import requests
            requests.get(f"{ollama_url}/api/tags", timeout=3)
            synthetic = augmentor.augment_dataset(all_entries, max_entries=1000)
            template_entries = augmentor.generate_from_templates(n_per_category=n_template_per_cat)
            all_entries.extend(synthetic)
            all_entries.extend(template_entries)
            logger.info(f"Augmentation: +{len(synthetic)} varianti, +{len(template_entries)} template.")
        except Exception:
            logger.warning("Ollama non disponibile. Augmentation saltata.")

    # ----------------------------------------------------------------
    # Fase 4: Validazione + bilanciamento
    # ----------------------------------------------------------------
    logger.info("✅ Validazione dataset...")
    validator = DatasetValidator()
    valid_entries, val_report = validator.validate(all_entries)
    logger.info(f"  Input: {val_report['input']} → Valid: {val_report['valid']} "
                f"(rimossi: dup={val_report['removed_duplicate']}, "
                f"corti={val_report['removed_too_short']})")

    # ----------------------------------------------------------------
    # Fase 5: Split + export
    # ----------------------------------------------------------------
    logger.info("📁 Split train/val/test...")
    splitter = DatasetSplitter()
    splits = splitter.split(valid_entries, seed=seed)

    exporter = DatasetExporter(output_dir=SPLITS_DIR)
    jsonl_paths = exporter.export_jsonl(splits)
    instruct_paths = exporter.export_training_format(splits)
    stats_path = exporter.export_stats(valid_entries, splits, val_report)

    # ----------------------------------------------------------------
    # Fase 6: Indicizza in ChromaDB
    # ----------------------------------------------------------------
    logger.info("🗃️  Indicizzazione in ChromaDB...")
    n_indexed = exporter.export_to_chromadb(
        valid_entries,
        chroma_dir=chroma_dir,
        ollama_url=ollama_url
    )
    logger.info(f"  Indicizzati {n_indexed} casi reali in ChromaDB.")

    logger.info("✨ Dataset build completato!")
    return {
        "total_entries": len(valid_entries),
        "splits": {k: len(v) for k, v in splits.items()},
        "jsonl_paths": jsonl_paths,
        "instruct_paths": instruct_paths,
        "stats_path": stats_path,
        "chromadb_indexed": n_indexed,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Dataset builder per clausole vessatorie")
    parser.add_argument("--skip-scraping", action="store_true",
                        help="Salta scraping, usa dati già scaricati")
    parser.add_argument("--only-augment", action="store_true",
                        help="Solo data augmentation su dataset esistente")
    parser.add_argument("--no-llm", action="store_true",
                        help="Disabilita augmentation LLM")
    parser.add_argument("--model", default="llama3.2", help="Modello Ollama")
    parser.add_argument("--ollama-url", default="http://172.16.16.206:11434")
    parser.add_argument("--chroma-dir", default="../contract_analyzer/chroma_db")
    parser.add_argument("--augment-factor", type=int, default=3)
    parser.add_argument("--template-per-cat", type=int, default=10)
    parser.add_argument("--stats", action="store_true",
                        help="Mostra solo statistiche del dataset esistente")
    args = parser.parse_args()

    if args.stats:
        processed_path = PROCESSED_DIR / "entries.jsonl"
        if not processed_path.exists():
            print("Nessun dataset trovato. Esegui prima la build.")
            sys.exit(1)
        # Carica e mostra stats
        build_dataset(skip_scraping=True, only_augment=False, use_llm=False)
        return

    result = build_dataset(
        skip_scraping=args.skip_scraping,
        only_augment=args.only_augment,
        use_llm=not args.no_llm,
        ollama_model=args.model,
        ollama_url=args.ollama_url,
        chroma_dir=args.chroma_dir,
        augment_factor=args.augment_factor,
        n_template_per_cat=args.template_per_cat,
    )

    print("\nFile generati:")
    for k, v in result.items():
        if isinstance(v, dict):
            for kk, vv in v.items():
                print(f"  [{k}/{kk}] {vv}")
        else:
            print(f"  [{k}] {v}")


if __name__ == "__main__":
    main()
