"""
Scraper per fonti secondarie:
  1. EUR-Lex (direttiva 93/13/CEE, sentenze CGUE sulle clausole abusive)
  2. Dataset accademici (CLiC Unfair Terms, CUAD)
  3. Massime di giurisprudenza italiana (DeJure / Italgiure pubblico)
"""

import re
import time
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional
from agcm_scraper import RawDecision

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# EUR-Lex Scraper
# ---------------------------------------------------------------------------

class EURLexScraper:
    """
    Scarica sentenze della CGUE sulle clausole abusive via EUR-Lex SPARQL API.
    Endpoint pubblico e gratuito, nessuna autenticazione necessaria.
    """

    # API SPARQL pubblica di EUR-Lex
    SPARQL_ENDPOINT = "https://publications.europa.eu/webapi/rdf/sparql"

    # Endpoint REST EUR-Lex per la ricerca full-text
    SEARCH_API = "https://eur-lex.europa.eu/search.html"

    # CELEX della direttiva 93/13/CEE sulle clausole abusive
    DIRECTIVE_CELEX = "31993L0013"

    def __init__(self, output_dir: str = "./data/raw/eurlex", delay: float = 1.5):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.delay = delay

    def fetch_directive_text(self) -> Optional[RawDecision]:
        """Scarica il testo integrale della direttiva 93/13/CEE."""
        import requests

        url = f"https://eur-lex.europa.eu/legal-content/IT/TXT/HTML/?uri=CELEX:{self.DIRECTIVE_CELEX}"
        try:
            resp = requests.get(url, timeout=20, headers={"Accept-Language": "it"})
            resp.raise_for_status()
            text = self._extract_html_text(resp.text)

            return RawDecision(
                source="eurlex",
                decision_id=self.DIRECTIVE_CELEX,
                title="Direttiva 93/13/CEE - Clausole abusive nei contratti con i consumatori",
                date="1993-04-05",
                url=url,
                raw_text=text,
                metadata={"type": "directive", "celex": self.DIRECTIVE_CELEX}
            )
        except Exception as e:
            logger.warning(f"Impossibile scaricare direttiva EUR-Lex: {e}")
            return None

    def fetch_cgue_judgments(self, max_results: int = 50) -> List[RawDecision]:
        """
        Recupera sentenze CGUE che citano la direttiva 93/13/CEE
        usando la SPARQL API di EUR-Lex.
        """
        import requests

        query = f"""
        PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
        PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        
        SELECT DISTINCT ?work ?celex ?title ?date
        WHERE {{
            ?work cdm:work_cites_work <http://publications.europa.eu/resource/celex/{self.DIRECTIVE_CELEX}> .
            ?work cdm:resource_legal_id_celex ?celex .
            ?work cdm:work_date_document ?date .
            OPTIONAL {{ ?work cdm:work_title ?title . }}
            FILTER(regex(?celex, "^6[12]", "i"))  # solo sentenze CGUE
        }}
        ORDER BY DESC(?date)
        LIMIT {max_results}
        """

        decisions = []
        try:
            resp = requests.get(
                self.SPARQL_ENDPOINT,
                params={"query": query, "format": "application/sparql-results+json"},
                timeout=30
            )
            resp.raise_for_status()
            results = resp.json().get("results", {}).get("bindings", [])

            for binding in results:
                celex = binding.get("celex", {}).get("value", "")
                title = binding.get("title", {}).get("value", "")
                date = binding.get("date", {}).get("value", "")[:10]

                # Scarica il testo della sentenza
                decision_url = f"https://eur-lex.europa.eu/legal-content/IT/TXT/HTML/?uri=CELEX:{celex}"
                text = self._fetch_text(decision_url)
                if not text:
                    continue

                decisions.append(RawDecision(
                    source="eurlex_cgue",
                    decision_id=celex,
                    title=title or f"Sentenza CGUE {celex}",
                    date=date,
                    url=decision_url,
                    raw_text=text,
                    metadata={"type": "judgment", "celex": celex}
                ))
                time.sleep(self.delay)
                logger.info(f"  Sentenza CGUE: {celex} ({date})")

        except Exception as e:
            logger.warning(f"Errore SPARQL EUR-Lex: {e}")

        return decisions

    def _fetch_text(self, url: str) -> str:
        import requests
        try:
            resp = requests.get(url, timeout=20, headers={"Accept-Language": "it"})
            resp.raise_for_status()
            return self._extract_html_text(resp.text)
        except Exception:
            return ""

    def _extract_html_text(self, html: str) -> str:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            main = (
                soup.find("div", class_="eli-main-title") or
                soup.find("div", id="document1") or
                soup.find("main") or
                soup
            )
            return main.get_text(separator="\n", strip=True)
        except ImportError:
            return re.sub(r"<[^>]+>", " ", html)


# ---------------------------------------------------------------------------
# Scraper dataset accademici: CLiC Unfair Terms
# ---------------------------------------------------------------------------

class CLiCDatasetLoader:
    """
    Carica il dataset CLiC (Unfair Terms in Online Contracts).
    Disponibile su GitHub: https://github.com/lacl-upec/unfair-terms-detection
    
    Contiene ~9.000 clausole in inglese con label (unfair/fair) e categoria.
    Usiamo LLM per tradurre in italiano quelle più rilevanti.
    """

    GITHUB_RAW = "https://raw.githubusercontent.com/lacl-upec/unfair-terms-detection/master/data"
    DATASET_FILES = {
        "train": f"{GITHUB_RAW}/train.jsonl",
        "test": f"{GITHUB_RAW}/test.jsonl",
        "dev": f"{GITHUB_RAW}/dev.jsonl",
    }

    # Mappa categorie CLiC → articoli Codice del Consumo italiano
    CATEGORY_MAPPING = {
        "Limitation of liability": "art33_co2_a",
        "Unilateral change": "art33_co2_i",
        "Unilateral termination": "art33_co2_f",
        "Content removal": "art33_co2_b",
        "Contract by using": "art33_co2_c",
        "Jurisdiction": "art33_co2_o",
        "Arbitration": "art33_co2_o",
    }

    def __init__(self, output_dir: str = "./data/raw/clic", download: bool = True):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.download = download

    def load(self) -> List[RawDecision]:
        """Scarica e converte il dataset CLiC in RawDecision."""
        import requests
        decisions = []

        for split, url in self.DATASET_FILES.items():
            local_path = self.output_dir / f"{split}.jsonl"

            # Scarica se non presente
            if self.download and not local_path.exists():
                try:
                    resp = requests.get(url, timeout=20)
                    resp.raise_for_status()
                    local_path.write_bytes(resp.content)
                    logger.info(f"Scaricato CLiC {split}: {local_path}")
                except Exception as e:
                    logger.warning(f"Impossibile scaricare CLiC {split}: {e}")
                    continue

            if not local_path.exists():
                continue

            # Leggi JSONL
            with local_path.open(encoding="utf-8") as f:
                for i, line in enumerate(f):
                    if not line.strip():
                        continue
                    try:
                        item = json.loads(line)
                        decision = self._convert_item(item, split, i)
                        if decision:
                            decisions.append(decision)
                    except json.JSONDecodeError:
                        continue

        logger.info(f"Caricate {len(decisions)} clausole dal dataset CLiC.")
        return decisions

    def _convert_item(self, item: dict, split: str, idx: int) -> Optional[RawDecision]:
        """Converte un item CLiC in RawDecision."""
        text = item.get("text", item.get("clause", "")).strip()
        if not text or len(text) < 20:
            return None

        category = item.get("category", "")
        is_unfair = item.get("label", item.get("unfair", 0)) == 1

        article_ref = self.CATEGORY_MAPPING.get(category, "art33_co1")

        return RawDecision(
            source="clic",
            decision_id=f"clic_{split}_{idx:05d}",
            title=f"CLiC: {category or 'Clausola contrattuale'}",
            date="",
            url="https://github.com/lacl-upec/unfair-terms-detection",
            raw_text=text,
            metadata={
                "split": split,
                "is_unfair": is_unfair,
                "category": category,
                "article_ref": article_ref,
                "language": "en",      # da tradurre
            }
        )


# ---------------------------------------------------------------------------
# Scraper massime giurisprudenza italiana
# ---------------------------------------------------------------------------

class ItalianCaseLawScraper:
    """
    Raccoglie massime di giurisprudenza italiana sulle clausole vessatorie.
    
    Fonti:
    - Corte di Cassazione (https://www.cortedicassazione.it)  
    - Tribunale di Roma, Milano (sezioni consumatori)
    - Portale italiano di giustizia (dati aperti)
    """

    CASSAZIONE_BASE = "https://www.cortedicassazione.it"
    GIUSTIZIA_API = "https://dati.giustizia.it/api"

    # Termini di ricerca per la giurisprudenza
    SEARCH_TERMS = [
        "clausola vessatoria consumatore",
        "nullità protezione art 36",
        "squilibrio significativo contratto",
        "clausola abusiva codice consumo",
    ]

    def __init__(self, output_dir: str = "./data/raw/caselaw", delay: float = 2.0):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.delay = delay

    def fetch_massime(self) -> List[RawDecision]:
        """
        Recupera massime di giurisprudenza.
        Usa il portale open data del Ministero della Giustizia.
        """
        import requests
        decisions = []
        session = requests.Session()
        session.headers["User-Agent"] = "LegalResearchBot/1.0 academic-use"

        # Tentativo API dati aperti giustizia
        for term in self.SEARCH_TERMS[:2]:  # limita le richieste
            try:
                resp = session.get(
                    f"{self.GIUSTIZIA_API}/search",
                    params={"q": term, "type": "sentenza", "limit": 20},
                    timeout=10
                )
                if resp.status_code == 200:
                    items = resp.json().get("items", [])
                    for item in items:
                        dec = self._parse_massima(item)
                        if dec:
                            decisions.append(dec)
                time.sleep(self.delay)
            except Exception as e:
                logger.debug(f"API giustizia non disponibile: {e}")

        logger.info(f"Recuperate {len(decisions)} massime giurisprudenziali.")
        return decisions

    def _parse_massima(self, item: dict) -> Optional[RawDecision]:
        """Converte un item dell'API giustizia in RawDecision."""
        text = item.get("testo", item.get("massima", item.get("text", "")))
        if not text or len(text) < 50:
            return None

        return RawDecision(
            source="caselaw_it",
            decision_id=str(item.get("id", hash(text))),
            title=item.get("titolo", item.get("numero", "Sentenza")),
            date=item.get("data", ""),
            url=item.get("url", ""),
            raw_text=text,
            metadata={
                "court": item.get("tribunale", item.get("court", "")),
                "numero": item.get("numero", ""),
            }
        )
