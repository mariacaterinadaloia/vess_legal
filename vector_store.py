"""
Database vettoriale per GraphRAG.
Usa ChromaDB + embedding via Ollama (o sentence-transformers come fallback).
Contiene gli articoli del Codice del Consumo e regole sillogistiche.
"""

import json
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class VectorStore:
    """
    Wrapper per ChromaDB che espone i metodi necessari alla pipeline.
    - Indicizza articoli di legge e regole sillogistiche
    - Ricerca semantica per clausola da analizzare
    """

    COLLECTION_LEGAL = "legal_articles"
    COLLECTION_SYLLOGISMS = "syllogism_rules"

    def __init__(
        self,
        persist_directory: str = "./chroma_db",
        embedding_model: str = "nomic-embed-text",   # modello Ollama per embedding
        use_ollama_embeddings: bool = True,
        ollama_base_url: str = "http://172.16.16.206:11434",
    ):
        self.persist_directory = persist_directory
        self.embedding_model = embedding_model
        self.use_ollama_embeddings = use_ollama_embeddings
        self.ollama_base_url = ollama_base_url
        self._client = None
        self._col_legal = None
        self._col_syllogisms = None
        self._ef = None  # embedding function

    def initialize(self) -> None:
        """Inizializza il client ChromaDB e le collection."""
        try:
            import chromadb
            from chromadb.config import Settings
        except ImportError:
            raise ImportError(
                "chromadb non installato. Esegui: pip install chromadb"
            )

        self._client = chromadb.PersistentClient(path=self.persist_directory)
        self._ef = self._build_embedding_function()

        self._col_legal = self._client.get_or_create_collection(
            name=self.COLLECTION_LEGAL,
            embedding_function=self._ef,
            metadata={"description": "Articoli Codice del Consumo art. 33-38"}
        )
        self._col_syllogisms = self._client.get_or_create_collection(
            name=self.COLLECTION_SYLLOGISMS,
            embedding_function=self._ef,
            metadata={"description": "Regole sillogistiche per clausole vessatorie"}
        )

        logger.info(
            f"VectorStore inizializzato: {self.persist_directory} | "
            f"articoli={self._col_legal.count()} | "
            f"sillogismi={self._col_syllogisms.count()}"
        )

    def _build_embedding_function(self):
        """Costruisce la funzione di embedding (Ollama o sentence-transformers)."""
        if self.use_ollama_embeddings:
            return self._build_ollama_ef()
        else:
            return self._build_st_ef()

    def _build_ollama_ef(self):
        """Embedding via Ollama (nomic-embed-text o mxbai-embed-large)."""
        import requests

        class OllamaEF:
            def __init__(self, model, base_url):
                self.model = model
                self.base_url = base_url

            def __call__(self, input: List[str]) -> List[List[float]]:
                embeddings = []
                for text in input:
                    resp = requests.post(
                        f"{self.base_url}/api/embeddings",
                        json={"model": self.model, "prompt": text},
                        timeout=30
                    )
                    resp.raise_for_status()
                    embeddings.append(resp.json()["embedding"])
                return embeddings

        logger.info(f"Usando Ollama embedding: {self.embedding_model}")
        return OllamaEF(self.embedding_model, self.ollama_base_url)

    def _build_st_ef(self):
        """Fallback: embedding via sentence-transformers (locale, no Ollama)."""
        try:
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
            logger.info("Usando sentence-transformers per embedding")
            return SentenceTransformerEmbeddingFunction(
                model_name="paraphrase-multilingual-MiniLM-L12-v2"
            )
        except ImportError:
            logger.warning("sentence-transformers non disponibile, uso embedding default ChromaDB")
            return None

    def populate_legal_articles(self, articles: List[Dict[str, Any]]) -> int:
        """
        Indicizza gli articoli di legge nel vector store.
        Ritorna il numero di articoli aggiunti.
        """
        if self._col_legal is None:
            raise RuntimeError("VectorStore non inizializzato. Chiama initialize() prima.")

        existing_ids = set(self._col_legal.get(include=[])["ids"])
        new_articles = [a for a in articles if a["id"] not in existing_ids]

        if not new_articles:
            logger.info("Tutti gli articoli già presenti nel vector store.")
            return 0

        self._col_legal.add(
            ids=[a["id"] for a in new_articles],
            documents=[a["text"] for a in new_articles],
            metadatas=[{
                "title": a["title"],
                "category": a.get("category", ""),
                "keywords": ", ".join(a.get("keywords", []))
            } for a in new_articles]
        )

        logger.info(f"Aggiunti {len(new_articles)} articoli al vector store.")
        return len(new_articles)

    def populate_syllogism_rules(self, rules: List[Dict[str, Any]]) -> int:
        """
        Indicizza le regole sillogistiche nel vector store.
        """
        if self._col_syllogisms is None:
            raise RuntimeError("VectorStore non inizializzato. Chiama initialize() prima.")

        existing_ids = set(self._col_syllogisms.get(include=[])["ids"])
        new_rules = [r for r in rules if r["id"] not in existing_ids]

        if not new_rules:
            logger.info("Tutte le regole sillogistiche già presenti.")
            return 0

        self._col_syllogisms.add(
            ids=[r["id"] for r in new_rules],
            documents=[r["major_premise"] for r in new_rules],
            metadatas=[{
                "name": r["name"],
                "severity": r["severity"],
                "article_ref": r["article_ref"],
                "trigger_keywords": ", ".join(r.get("trigger_keywords", [])),
                "conclusion_template": r["conclusion_template"]
            } for r in new_rules]
        )

        logger.info(f"Aggiunte {len(new_rules)} regole sillogistiche al vector store.")
        return len(new_rules)

    def retrieve_relevant_articles(
        self,
        clause_text: str,
        n_results: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Recupera gli articoli di legge più rilevanti per una clausola.
        Implementa il retrieval del GraphRAG.
        """
        if self._col_legal is None or self._col_legal.count() == 0:
            logger.warning("Collection articoli vuota.")
            return []

        results = self._col_legal.query(
            query_texts=[clause_text],
            n_results=min(n_results, self._col_legal.count()),
            include=["documents", "metadatas", "distances"]
        )

        articles = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
            articles.append({
                "text": doc,
                "title": meta.get("title", ""),
                "category": meta.get("category", ""),
                "keywords": meta.get("keywords", "").split(", "),
                "relevance_score": 1 - dist  # ChromaDB usa distanza coseno [0,2]
            })

        return sorted(articles, key=lambda x: x["relevance_score"], reverse=True)

    def retrieve_relevant_syllogisms(
        self,
        clause_text: str,
        n_results: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Recupera le regole sillogistiche più applicabili a una clausola.
        """
        if self._col_syllogisms is None or self._col_syllogisms.count() == 0:
            logger.warning("Collection sillogismi vuota.")
            return []

        results = self._col_syllogisms.query(
            query_texts=[clause_text],
            n_results=min(n_results, self._col_syllogisms.count()),
            include=["documents", "metadatas", "distances"]
        )

        rules = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
            rules.append({
                "major_premise": doc,
                "name": meta.get("name", ""),
                "severity": meta.get("severity", "media"),
                "article_ref": meta.get("article_ref", ""),
                "conclusion_template": meta.get("conclusion_template", ""),
                "relevance_score": 1 - dist
            })

        return sorted(rules, key=lambda x: x["relevance_score"], reverse=True)

    def stats(self) -> Dict[str, int]:
        """Restituisce statistiche sulle collection."""
        return {
            "legal_articles": self._col_legal.count() if self._col_legal else 0,
            "syllogism_rules": self._col_syllogisms.count() if self._col_syllogisms else 0,
        }


def build_and_populate_store(
    persist_directory: str = "./chroma_db",
    use_ollama: bool = True,
    ollama_url: str = "http://172.16.16.206:11434"
) -> VectorStore:
    """
    Factory: crea e popola il vector store con la knowledge base legale.
    Chiama questa funzione una volta sola; i dati vengono persistiti su disco.
    """
    from legal_knowledge_base import LEGAL_ARTICLES, SYLLOGISM_RULES

    store = VectorStore(
        persist_directory=persist_directory,
        use_ollama_embeddings=use_ollama,
        ollama_base_url=ollama_url
    )
    store.initialize()
    added_arts = store.populate_legal_articles(LEGAL_ARTICLES)
    added_syls = store.populate_syllogism_rules(SYLLOGISM_RULES)
    logger.info(f"Store popolato: +{added_arts} articoli, +{added_syls} sillogismi.")
    return store
