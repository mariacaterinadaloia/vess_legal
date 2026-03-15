"""
Scraper per i provvedimenti AGCM (Autorità Garante della Concorrenza e del Mercato)
relativi a clausole vessatorie nei contratti con i consumatori.

Fonti:
  - https://www.agcm.it/competenze/tutela-del-consumatore/
  - Sezione "Pratiche commerciali scorrette e clausole vessatorie"
  - Registro provvedimenti pubblico

Output: lista di RawDecision con testo del provvedimento + metadati
"""

import re
import time
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class RawDecision:
    """Provvedimento grezzo scaricato dalla fonte."""
    source: str                          # "agcm" | "eurlex" | "clic"
    decision_id: str                     # es. "PS12345"
    title: str
    date: str                            # ISO 8601
    url: str
    raw_text: str                        # testo integrale
    pdf_path: Optional[str] = None       # percorso PDF locale (se scaricato)
    metadata: dict = field(default_factory=dict)


class AGCMScraper:
    """
    Scarica i provvedimenti AGCM sulle clausole vessatorie.

    L'AGCM pubblica i provvedimenti come PDF e HTML sul proprio sito.
    Usiamo l'endpoint di ricerca della sezione tutela consumatori.
    """

    BASE_URL = "https://www.agcm.it"
    SEARCH_URL = (
        "https://www.agcm.it/competenze/tutela-del-consumatore/indagini-conoscitive-e-segnalazioni"
    )
    # URL dell'API pubblica del registro provvedimenti AGCM
    REGISTRY_URL = "https://www.agcm.it/competenze/tutela-del-consumatore/"
    
    # Termini di ricerca per filtrare i provvedimenti rilevanti
    SEARCH_TERMS = [
        "clausole vessatorie",
        "clausola abusiva",
        "codice del consumo",
        "art. 33",
        "squilibrio contrattuale",
    ]

    def __init__(
        self,
        output_dir: str = "./data/raw/agcm",
        delay_seconds: float = 2.0,       # cortesia verso il server
        max_pages: int = 20,
        download_pdfs: bool = True,
    ):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.delay = delay_seconds
        self.max_pages = max_pages
        self.download_pdfs = download_pdfs
        self._session = None

    def _get_session(self):
        """Crea una sessione requests con header rispettosi."""
        if self._session is None:
            import requests
            self._session = requests.Session()
            self._session.headers.update({
                "User-Agent": (
                    "Mozilla/5.0 (compatible; LegalResearchBot/1.0; "
                    "+https://github.com/your-repo) "
                    "academic-research-clausole-vessatorie"
                ),
                "Accept": "text/html,application/xhtml+xml,application/pdf",
                "Accept-Language": "it-IT,it;q=0.9",
            })
        return self._session

    def fetch_decisions(self) -> List[RawDecision]:
        """
        Scarica i provvedimenti AGCM sulle clausole vessatorie.
        Combina scraping web + download PDF.
        """
        decisions = []

        # Strategia 1: pagine HTML del sito AGCM
        logger.info("Recupero provvedimenti AGCM (HTML)...")
        html_decisions = self._scrape_html_list()
        decisions.extend(html_decisions)

        # Strategia 2: archivio provvedimenti (formato strutturato)
        logger.info("Recupero archivio provvedimenti AGCM...")
        archive_decisions = self._scrape_archive()
        decisions.extend(archive_decisions)

        # Deduplicazione per decision_id
        seen = set()
        unique = []
        for d in decisions:
            if d.decision_id not in seen:
                seen.add(d.decision_id)
                unique.append(d)

        logger.info(f"Recuperati {len(unique)} provvedimenti unici AGCM.")
        return unique

    def _scrape_html_list(self) -> List[RawDecision]:
        """Scarica la lista HTML dei provvedimenti dalla sezione tutela consumatori."""
        import requests
        session = self._get_session()
        decisions = []

        # URL delle pagine dei provvedimenti AGCM per clausole
        urls_to_try = [
            "https://www.agcm.it/competenze/tutela-del-consumatore/clausole-vessatorie",
            "https://www.agcm.it/competenze/tutela-del-consumatore/",
        ]

        for base_url in urls_to_try:
            for page in range(1, self.max_pages + 1):
                url = f"{base_url}?page={page}"
                try:
                    resp = session.get(url, timeout=15)
                    if resp.status_code == 404:
                        break
                    resp.raise_for_status()

                    page_decisions = self._parse_html_page(resp.text, resp.url)
                    if not page_decisions:
                        logger.info(f"Nessun provvedimento a pagina {page}, stop.")
                        break

                    decisions.extend(page_decisions)
                    logger.info(f"  Pagina {page}: +{len(page_decisions)} provvedimenti")
                    time.sleep(self.delay)

                except requests.RequestException as e:
                    logger.warning(f"Errore recupero {url}: {e}")
                    break

        return decisions

    def _parse_html_page(self, html: str, base_url: str) -> List[RawDecision]:
        """Estrae i link ai provvedimenti da una pagina HTML AGCM."""
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            logger.warning("beautifulsoup4 non installato. Installa con: pip install beautifulsoup4 lxml")
            return []

        soup = BeautifulSoup(html, "lxml")
        decisions = []

        # Cerca i link ai provvedimenti (pattern tipico del sito AGCM)
        for link in soup.find_all("a", href=True):
            href = link["href"]
            text = link.get_text(strip=True)

            # Filtra solo i link a provvedimenti rilevanti
            if not any(term.lower() in text.lower() for term in self.SEARCH_TERMS):
                if not re.search(r"PS\d{4,}", href):  # codice provvedimento AGCM
                    continue

            # Costruisci URL assoluto
            if href.startswith("/"):
                full_url = self.BASE_URL + href
            elif href.startswith("http"):
                full_url = href
            else:
                continue

            # Estrai ID provvedimento
            decision_id = self._extract_decision_id(href, text)

            # Recupera il testo del provvedimento
            decision_text = self._fetch_decision_text(full_url)
            if not decision_text:
                continue

            decisions.append(RawDecision(
                source="agcm",
                decision_id=decision_id,
                title=text[:200],
                date=self._extract_date(text, decision_text),
                url=full_url,
                raw_text=decision_text,
            ))

        return decisions

    def _scrape_archive(self) -> List[RawDecision]:
        """
        Tenta di accedere all'archivio strutturato AGCM.
        Alcuni dati sono disponibili anche via API REST non documentata.
        """
        import requests
        session = self._get_session()
        decisions = []

        # L'AGCM ha un archivio ricercabile - tentiamo endpoint comuni
        api_endpoints = [
            "https://www.agcm.it/api/provvedimenti?tipo=CV",      # clausole vessatorie
            "https://www.agcm.it/api/search?q=clausole+vessatorie&type=provvedimento",
        ]

        for endpoint in api_endpoints:
            try:
                resp = session.get(endpoint, timeout=10)
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                        parsed = self._parse_api_response(data)
                        decisions.extend(parsed)
                    except Exception:
                        pass
            except Exception:
                pass
            time.sleep(self.delay)

        return decisions

    def _parse_api_response(self, data: dict) -> List[RawDecision]:
        """Parsifica una risposta JSON dell'API AGCM."""
        decisions = []
        items = data.get("items", data.get("results", data.get("data", [])))

        for item in items:
            if not isinstance(item, dict):
                continue
            decisions.append(RawDecision(
                source="agcm",
                decision_id=str(item.get("id", item.get("codice", ""))),
                title=item.get("titolo", item.get("title", "")),
                date=item.get("data", item.get("date", "")),
                url=item.get("url", item.get("link", "")),
                raw_text=item.get("testo", item.get("text", item.get("contenuto", ""))),
                metadata=item
            ))
        return decisions

    def _fetch_decision_text(self, url: str) -> str:
        """Scarica il testo di un singolo provvedimento (HTML o PDF)."""
        import requests
        session = self._get_session()

        try:
            resp = session.get(url, timeout=20)
            resp.raise_for_status()

            # PDF → estrai testo
            if "application/pdf" in resp.headers.get("content-type", "") or url.endswith(".pdf"):
                return self._extract_pdf_text(resp.content, url)

            # HTML → estrai testo
            return self._extract_html_text(resp.text)

        except Exception as e:
            logger.debug(f"Impossibile recuperare {url}: {e}")
            return ""

    def _extract_pdf_text(self, pdf_bytes: bytes, url: str) -> str:
        """Estrae testo da un PDF usando pdfplumber o pypdf2."""
        # Salva localmente
        filename = re.sub(r"[^\w]", "_", url.split("/")[-1]) + ".pdf"
        pdf_path = self.output_dir / filename

        if self.download_pdfs:
            pdf_path.write_bytes(pdf_bytes)

        # Estrai testo
        try:
            import pdfplumber
            with pdfplumber.open(pdf_path if self.download_pdfs else __import__("io").BytesIO(pdf_bytes)) as pdf:
                return "\n".join(
                    page.extract_text() or "" for page in pdf.pages
                )
        except ImportError:
            pass

        try:
            import PyPDF2
            import io
            reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            logger.warning("Installa pdfplumber o PyPDF2 per estrarre testo dai PDF.")
            return ""

    def _extract_html_text(self, html: str) -> str:
        """Estrae testo pulito da HTML."""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")
            # Rimuovi script, style, navigazione
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            # Prendi il contenuto principale
            main = soup.find("main") or soup.find("article") or soup.find("div", class_=re.compile("content|testo|body"))
            return (main or soup).get_text(separator="\n", strip=True)
        except ImportError:
            return re.sub(r"<[^>]+>", " ", html)

    def _extract_decision_id(self, href: str, text: str) -> str:
        """Estrae il codice identificativo del provvedimento."""
        # Pattern PS12345 (codice AGCM standard)
        match = re.search(r"PS\d{3,}", href + " " + text)
        if match:
            return match.group()
        # Fallback: hash dell'URL
        return str(abs(hash(href)))[:8]

    def _extract_date(self, title: str, text: str) -> str:
        """Estrae la data dal testo del provvedimento."""
        patterns = [
            r"(\d{1,2})[/\.\-](\d{1,2})[/\.\-](\d{4})",
            r"(\d{4})[/\.\-](\d{1,2})[/\.\-](\d{1,2})",
        ]
        combined = title + " " + text[:500]
        for pat in patterns:
            m = re.search(pat, combined)
            if m:
                groups = m.groups()
                if len(groups[0]) == 4:  # YYYY-MM-DD
                    return f"{groups[0]}-{groups[1]:0>2}-{groups[2]:0>2}"
                else:  # DD/MM/YYYY
                    return f"{groups[2]}-{groups[1]:0>2}-{groups[0]:0>2}"
        return datetime.now().strftime("%Y-%m-%d")
