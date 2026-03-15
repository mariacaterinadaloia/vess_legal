"""
Estrattore di clausole da testi contrattuali tramite regex.
Fase 1 della pipeline: Contratto → Clausole.
"""

import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class Clause:
    id: int
    text: str
    original_text: str
    article_number: str = ""
    position: int = 0
    length: int = 0
    metadata: dict = field(default_factory=dict)


class ClauseExtractor:
    """
    Estrae clausole da un testo contrattuale usando pattern regex.
    Supporta diversi formati: articoli numerati, punti elenco, sezioni.
    """

    # Pattern per articoli numerati (Art. 1, Articolo 1, 1., 1) ...)
    ARTICLE_PATTERNS = [
        # Articolo 1. - Titolo\nTesto
        r'(?:Art(?:icolo)?\.?\s*(\d+(?:\.\d+)*)[\s\.\-:]+)([^\n]+(?:\n(?!Art(?:icolo)?\.?\s*\d).*)*)',
        # 1. Testo della clausola
        r'(?:^|\n)(\d+(?:\.\d+)*)\.\s+(.+?)(?=\n\d+\.|$)',
        # CLAUSOLA 1 - titolo
        r'(?:CLAUSOLA|Clausola)\s+(\d+)\s*[\-:\.]\s*(.+?)(?=(?:CLAUSOLA|Clausola)\s+\d+|$)',
    ]

    # Pattern per sezioni con titolo maiuscolo
    SECTION_PATTERN = re.compile(
        r'\n([A-Z][A-Z\s]{3,50})\n(.+?)(?=\n[A-Z][A-Z\s]{3,50}\n|$)',
        re.DOTALL
    )

    # Pattern per bullet points e liste
    BULLET_PATTERN = re.compile(
        r'(?:^|\n)[•\-\*]\s+(.+?)(?=\n[•\-\*]|\n\n|$)',
        re.DOTALL
    )

    # Clausole da escludere (intestazioni, firme, date)
    NOISE_PATTERNS = [
        r'^(?:CONTRATTO|CONTRACT|ACCORDO|AGREEMENT)\s*$',
        r'(?:firma|signature|data|date|luogo|place)\s*:',
        r'(?:il\s+)?(?:presente\s+)?contratto\s+(?:è\s+)?(?:stipulato|redatto)',
        r'^\s*$',
    ]

    def __init__(self, min_clause_length: int = 30, max_clause_length: int = 2000):
        self.min_clause_length = min_clause_length
        self.max_clause_length = max_clause_length
        self._noise_re = [re.compile(p, re.IGNORECASE) for p in self.NOISE_PATTERNS]

    def extract(self, contract_text: str) -> List[Clause]:
        """
        Estrae tutte le clausole da un testo contrattuale.
        Tenta prima il parsing strutturato, poi il fallback su paragrafi.
        """
        contract_text = self._preprocess(contract_text)
        clauses = []

        # Tentativo 1: articoli numerati
        clauses = self._extract_numbered_articles(contract_text)

        # Tentativo 2: sezioni con titolo maiuscolo
        if len(clauses) < 3:
            clauses = self._extract_sections(contract_text)

        # Fallback: paragrafi separati da doppio a capo
        if len(clauses) < 3:
            clauses = self._extract_paragraphs(contract_text)

        # Filtro, deduplicazione, pulizia
        clauses = self._filter_and_clean(clauses)

        return clauses

    def _preprocess(self, text: str) -> str:
        """Normalizza il testo prima dell'estrazione."""
        # Normalizza a capo
        text = re.sub(r'\r\n', '\n', text)
        text = re.sub(r'\r', '\n', text)
        # Rimuovi spazi multipli (ma mantieni a capo)
        text = re.sub(r'[ \t]+', ' ', text)
        # Normalizza punteggiatura
        text = re.sub(r'\.{3,}', '…', text)
        return text.strip()

    def _extract_numbered_articles(self, text: str) -> List[Clause]:
        """Estrae articoli con numerazione esplicita."""
        clauses = []
        # Pattern principale: Art. X / Articolo X / X.
        pattern = re.compile(
            r'(?:(?:Art(?:icolo)?\.?\s*)(\d+(?:\.\d+)*)[\s\.\-:]+([^\n]+))|'
            r'(?:^(\d+(?:\.\d+)*)\.\s+(.+?)(?=\n\d+\.|$))',
            re.MULTILINE | re.DOTALL
        )

        # Approccio split: dividi il testo sulle intestazioni degli articoli
        split_pattern = re.compile(
            r'(?:Art(?:icolo)?\.?\s*\d+[\s\.\-:]+|(?<=\n)\d+\.\s)',
            re.IGNORECASE
        )

        parts = split_pattern.split(text)
        headers = split_pattern.findall(text)

        for i, (header, body) in enumerate(zip(headers, parts[1:])):
            art_num = re.search(r'\d+(?:\.\d+)*', header)
            clause = Clause(
                id=i + 1,
                text=body.strip(),
                original_text=header + body,
                article_number=art_num.group() if art_num else str(i + 1),
                position=text.find(header),
                length=len(body)
            )
            clauses.append(clause)

        return clauses

    def _extract_sections(self, text: str) -> List[Clause]:
        """Estrae sezioni con titolo in maiuscolo."""
        clauses = []
        matches = self.SECTION_PATTERN.finditer(text)
        for i, m in enumerate(matches):
            clause = Clause(
                id=i + 1,
                text=m.group(2).strip(),
                original_text=m.group(0),
                article_number=m.group(1).strip(),
                position=m.start(),
                length=len(m.group(2))
            )
            clauses.append(clause)
        return clauses

    def _extract_paragraphs(self, text: str) -> List[Clause]:
        """Fallback: estrae paragrafi separati da righe vuote."""
        paragraphs = re.split(r'\n{2,}', text)
        clauses = []
        for i, para in enumerate(paragraphs):
            para = para.strip()
            if len(para) >= self.min_clause_length:
                clauses.append(Clause(
                    id=i + 1,
                    text=para,
                    original_text=para,
                    article_number=str(i + 1),
                    position=text.find(para),
                    length=len(para)
                ))
        return clauses

    def _filter_and_clean(self, clauses: List[Clause]) -> List[Clause]:
        """Filtra clausole rumore e pulisce il testo."""
        filtered = []
        seen_texts = set()

        for clause in clauses:
            text = clause.text.strip()

            # Lunghezza minima/massima
            if len(text) < self.min_clause_length:
                continue
            if len(text) > self.max_clause_length:
                text = text[:self.max_clause_length] + "…"

            # Rimuovi clausole rumore
            if any(p.search(text) for p in self._noise_re):
                continue

            # Deduplicazione (fuzzy: primi 80 caratteri)
            key = text[:80].lower().strip()
            if key in seen_texts:
                continue
            seen_texts.add(key)

            clause.text = text
            filtered.append(clause)

        return filtered

    def get_summary(self, clauses: List[Clause]) -> str:
        """Restituisce un riepilogo delle clausole estratte."""
        if not clauses:
            return "Nessuna clausola estratta."
        lines = [f"Clausole estratte: {len(clauses)}"]
        for c in clauses:
            art = f"Art. {c.article_number}" if c.article_number else f"§{c.id}"
            preview = c.text[:80].replace('\n', ' ') + ("…" if len(c.text) > 80 else "")
            lines.append(f"  [{art}] {preview}")
        return "\n".join(lines)
