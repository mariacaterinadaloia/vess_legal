"""
Base di conoscenza legale - Codice del Consumo (D.Lgs. 206/2005)
Articoli 33-38 sulle clausole vessatorie nei contratti con i consumatori.
Usata per popolare il database vettoriale GraphRAG.
"""

LEGAL_ARTICLES = [
    {
        "id": "art33_co1",
        "title": "Art. 33 co. 1 - Definizione clausola vessatoria",
        "text": (
            "Nel contratto concluso tra il consumatore ed il professionista si considerano "
            "vessatorie le clausole che, malgrado la buona fede, determinano a carico del "
            "consumatore un significativo squilibrio dei diritti e degli obblighi derivanti "
            "dal contratto."
        ),
        "keywords": ["squilibrio significativo", "buona fede", "diritti", "obblighi", "consumatore"],
        "category": "definizione"
    },
    {
        "id": "art33_co2_a",
        "title": "Art. 33 co. 2 lett. a - Esclusione responsabilità",
        "text": (
            "Si presumono vessatorie fino a prova contraria le clausole che hanno per oggetto "
            "o per effetto di escludere o limitare la responsabilità del professionista in caso "
            "di morte o danno alla persona del consumatore, risultante da un fatto o da un'omissione "
            "del professionista."
        ),
        "keywords": ["esclusione responsabilità", "morte", "danno", "persona", "limitazione"],
        "category": "esclusione_responsabilita"
    },
    {
        "id": "art33_co2_b",
        "title": "Art. 33 co. 2 lett. b - Limitazione azioni consumatore",
        "text": (
            "Si presumono vessatorie le clausole che escludono o limitano le azioni o i diritti "
            "del consumatore nei confronti del professionista o di un'altra parte in caso di "
            "inadempimento totale o parziale o di adempimento inesatto da parte del professionista."
        ),
        "keywords": ["inadempimento", "limitazione diritti", "azioni consumatore", "adempimento inesatto"],
        "category": "limitazione_azioni"
    },
    {
        "id": "art33_co2_c",
        "title": "Art. 33 co. 2 lett. c - Adesione clausole non conosciute",
        "text": (
            "Si presumono vessatorie le clausole che prevedono l'adesione del consumatore come "
            "estesa a clausole che non ha avuto la possibilità di conoscere prima della conclusione "
            "del contratto."
        ),
        "keywords": ["clausole non conosciute", "adesione", "conclusione contratto", "possibilità conoscere"],
        "category": "clausole_occulte"
    },
    {
        "id": "art33_co2_d",
        "title": "Art. 33 co. 2 lett. d - Proroga automatica",
        "text": (
            "Si presumono vessatorie le clausole che prevedono un impegno definitivo del consumatore "
            "mentre l'esecuzione della prestazione del professionista è subordinata ad una condizione "
            "il cui adempimento dipende unicamente dalla sua volontà."
        ),
        "keywords": ["impegno definitivo", "condizione unilaterale", "volontà professionista", "proroga"],
        "category": "squilibrio_obblighi"
    },
    {
        "id": "art33_co2_e",
        "title": "Art. 33 co. 2 lett. e - Penale sproporzionata",
        "text": (
            "Si presumono vessatorie le clausole che prevedono a carico del consumatore, in caso "
            "di inadempimento o di ritardo nell'adempimento, il pagamento di una somma di denaro "
            "a titolo di risarcimento, clausola penale o altro titolo equivalente d'importo "
            "manifestamente eccessivo."
        ),
        "keywords": ["penale", "risarcimento eccessivo", "inadempimento", "somma eccessiva", "clausola penale"],
        "category": "penale_eccessiva"
    },
    {
        "id": "art33_co2_f",
        "title": "Art. 33 co. 2 lett. f - Recesso unilaterale professionista",
        "text": (
            "Si presumono vessatorie le clausole che riconoscono al solo professionista e non anche "
            "al consumatore la facoltà di recedere dal contratto, nonché permettere al professionista "
            "di trattenere anche solo in parte la somma versata dal consumatore a titolo di corrispettivo "
            "per prestazioni non ancora adempiute."
        ),
        "keywords": ["recesso unilaterale", "facoltà recesso", "trattenere somme", "corrispettivo"],
        "category": "recesso_asimmetrico"
    },
    {
        "id": "art33_co2_g",
        "title": "Art. 33 co. 2 lett. g - Disdetta con preavviso eccessivo",
        "text": (
            "Si presumono vessatorie le clausole che consentono al professionista di recedere da "
            "contratti a tempo indeterminato senza un ragionevole preavviso, tranne in caso di "
            "giusta causa."
        ),
        "keywords": ["preavviso", "recesso", "contratto indeterminato", "ragionevole preavviso"],
        "category": "preavviso_inadeguato"
    },
    {
        "id": "art33_co2_h",
        "title": "Art. 33 co. 2 lett. h - Proroga tacita",
        "text": (
            "Si presumono vessatorie le clausole che stabiliscono un termine eccessivamente anticipato "
            "rispetto alla scadenza del contratto entro il quale il consumatore deve comunicare la "
            "disdetta per non restare vincolato oltre la scadenza."
        ),
        "keywords": ["termine disdetta", "proroga tacita", "scadenza contratto", "comunicazione disdetta"],
        "category": "proroga_tacita"
    },
    {
        "id": "art33_co2_i",
        "title": "Art. 33 co. 2 lett. i - Modifica unilaterale contratto",
        "text": (
            "Si presumono vessatorie le clausole che consentono al professionista di modificare "
            "unilateralmente le clausole del contratto, ovvero le caratteristiche del prodotto o "
            "del servizio da fornire, senza un giustificato motivo indicato nel contratto stesso."
        ),
        "keywords": ["modifica unilaterale", "variazione contratto", "caratteristiche prodotto", "giustificato motivo"],
        "category": "modifica_unilaterale"
    },
    {
        "id": "art33_co2_l",
        "title": "Art. 33 co. 2 lett. l - Variazione prezzo",
        "text": (
            "Si presumono vessatorie le clausole che prevedono la facoltà del professionista di "
            "aumentare il prezzo del bene o del servizio senza che il consumatore possa recedere "
            "se il prezzo finale è eccessivamente elevato rispetto a quello originariamente convenuto."
        ),
        "keywords": ["aumento prezzo", "variazione prezzo", "recesso", "prezzo finale", "prezzo eccessivo"],
        "category": "variazione_prezzo"
    },
    {
        "id": "art33_co2_m",
        "title": "Art. 33 co. 2 lett. m - Interpretazione sfavorevole",
        "text": (
            "Si presumono vessatorie le clausole che riservano al professionista il potere di "
            "accertare la conformità del bene venduto o del servizio prestato a quello previsto "
            "nel contratto, ovvero attribuiscono al professionista il potere esclusivo di "
            "interpretare una clausola qualsiasi del contratto."
        ),
        "keywords": ["interpretazione unilaterale", "conformità", "potere esclusivo", "accertamento"],
        "category": "interpretazione_unilaterale"
    },
    {
        "id": "art33_co2_n",
        "title": "Art. 33 co. 2 lett. n - Esonero obblighi legali",
        "text": (
            "Si presumono vessatorie le clausole che limitano la responsabilità del professionista "
            "rispetto agli obblighi assunti dai suoi mandatari o subordinano l'adempimento delle "
            "sue obbligazioni al rispetto di particolari formalità."
        ),
        "keywords": ["mandatari", "formalità", "esonero responsabilità", "obbligazioni"],
        "category": "esonero_obblighi"
    },
    {
        "id": "art33_co2_o",
        "title": "Art. 33 co. 2 lett. o - Foro competente sfavorevole",
        "text": (
            "Si presumono vessatorie le clausole che obbligano il consumatore a rivolgersi "
            "esclusivamente ad un arbitro o ad una commissione arbitrale non disciplinata da "
            "disposizioni di legge, ovvero limitano le prove a disposizione del consumatore, "
            "o impongono a questi l'onere della prova che dovrebbe gravare sulla controparte."
        ),
        "keywords": ["foro competente", "arbitrato", "onere della prova", "limitazione prove", "giurisdizione"],
        "category": "foro_sfavorevole"
    },
    {
        "id": "art34",
        "title": "Art. 34 - Accertamento della natura vessatoria",
        "text": (
            "La vessatorietà di una clausola è valutata tenendo conto della natura del bene o "
            "del servizio oggetto del contratto e facendo riferimento alle circostanze esistenti "
            "al momento della sua conclusione ed alle altre clausole del contratto medesimo o "
            "di un altro collegato o da cui dipende. La valutazione del carattere vessatorio "
            "della clausola non riguarda la determinazione dell'oggetto del contratto, né "
            "l'adeguatezza del corrispettivo dei beni e dei servizi, purché tali elementi siano "
            "individuati in modo chiaro e comprensibile."
        ),
        "keywords": ["valutazione", "circostanze", "natura bene", "oggetto contratto", "comprensibile"],
        "category": "criteri_valutazione"
    },
    {
        "id": "art35",
        "title": "Art. 35 - Forma e interpretazione",
        "text": (
            "Nel caso di contratti di cui tutte le clausole o talune clausole siano proposte al "
            "consumatore per iscritto, tali clausole devono sempre essere redatte in modo chiaro "
            "e comprensibile. In caso di dubbio sul senso di una clausola, prevale "
            "l'interpretazione più favorevole al consumatore."
        ),
        "keywords": ["chiarezza", "comprensibilità", "interpretazione favorevole", "dubbio", "testo scritto"],
        "category": "forma_interpretazione"
    },
    {
        "id": "art36",
        "title": "Art. 36 - Nullità di protezione",
        "text": (
            "Le clausole considerate vessatorie ai sensi degli articoli 33 e 34 sono nulle mentre "
            "il contratto rimane valido per il resto. La nullità opera soltanto a vantaggio del "
            "consumatore e può essere rilevata d'ufficio dal giudice. Il venditore o fornitore "
            "può tuttavia dare esecuzione al contratto qualora esso possa sussistere senza quella "
            "clausola nulla."
        ),
        "keywords": ["nullità", "protezione", "contratto valido", "giudice", "d'ufficio", "consumatore"],
        "category": "nullita"
    },
]

# Sillogismi giuridici predefiniti (base regole per il motore sillogistico)
SYLLOGISM_RULES = [
    {
        "id": "syl_001",
        "name": "Squilibrio significativo",
        "major_premise": (
            "Qualsiasi clausola che, malgrado la buona fede, determina a carico del consumatore "
            "un significativo squilibrio dei diritti e degli obblighi è vessatoria (art. 33 co. 1)."
        ),
        "trigger_keywords": ["squilibrio", "unilateral", "solo il professionista", "esclusivamente"],
        "conclusion_template": (
            "La clausola '{clause_text_short}' crea un significativo squilibrio a favore del "
            "professionista → presunta VESSATORIA ai sensi dell'art. 33 co. 1."
        ),
        "severity": "alta",
        "article_ref": "art33_co1"
    },
    {
        "id": "syl_002",
        "name": "Esclusione responsabilità",
        "major_premise": (
            "Le clausole che escludono o limitano la responsabilità del professionista per "
            "danni alla persona sono nulle e di per sé vessatorie (art. 33 co. 2 lett. a)."
        ),
        "trigger_keywords": [
            "esclude responsabilità", "declina ogni responsabilità", "non risponde",
            "esonerato", "manleva", "limitazione responsabilità", "nessuna responsabilità"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' esclude o limita la responsabilità del professionista "
            "→ NULLA e VESSATORIA ai sensi dell'art. 33 co. 2 lett. a."
        ),
        "severity": "molto_alta",
        "article_ref": "art33_co2_a"
    },
    {
        "id": "syl_003",
        "name": "Penale eccessiva",
        "major_premise": (
            "Le clausole che prevedono, in caso di inadempimento del consumatore, il pagamento "
            "di somme manifestamente eccessive sono vessatorie (art. 33 co. 2 lett. e)."
        ),
        "trigger_keywords": [
            "penale", "clausola penale", "risarcimento forfettario", "somma a titolo di penale",
            "pena convenzionale", "indennizzo forfettario"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' prevede una penale potenzialmente eccessiva "
            "→ presunta VESSATORIA ai sensi dell'art. 33 co. 2 lett. e."
        ),
        "severity": "media",
        "article_ref": "art33_co2_e"
    },
    {
        "id": "syl_004",
        "name": "Recesso asimmetrico",
        "major_premise": (
            "Le clausole che riconoscono solo al professionista la facoltà di recedere dal contratto, "
            "escludendo o limitando tale diritto per il consumatore, sono vessatorie "
            "(art. 33 co. 2 lett. f)."
        ),
        "trigger_keywords": [
            "recede unilateralmente", "solo il venditore può recedere", "facoltà di recesso",
            "il fornitore si riserva", "diritto di recesso unilaterale"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' prevede un recesso asimmetrico a favore del solo "
            "professionista → VESSATORIA ai sensi dell'art. 33 co. 2 lett. f."
        ),
        "severity": "alta",
        "article_ref": "art33_co2_f"
    },
    {
        "id": "syl_005",
        "name": "Modifica unilaterale contratto",
        "major_premise": (
            "Le clausole che consentono al professionista di modificare unilateralmente le "
            "condizioni contrattuali senza giustificato motivo indicato nel contratto sono "
            "vessatorie (art. 33 co. 2 lett. i)."
        ),
        "trigger_keywords": [
            "modificare unilateralmente", "variare a sua discrezione", "si riserva il diritto di modificare",
            "può variare le condizioni", "modifica le tariffe"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' consente la modifica unilaterale del contratto "
            "→ VESSATORIA ai sensi dell'art. 33 co. 2 lett. i."
        ),
        "severity": "alta",
        "article_ref": "art33_co2_i"
    },
    {
        "id": "syl_006",
        "name": "Proroga tacita con termine breve",
        "major_premise": (
            "Le clausole che impongono un termine eccessivamente anticipato per la disdetta, "
            "obbligando il consumatore a disdire molto prima della scadenza per non restare "
            "vincolato, sono vessatorie (art. 33 co. 2 lett. h)."
        ),
        "trigger_keywords": [
            "disdetta entro", "comunicare disdetta", "proroga automatica", "rinnovo automatico",
            "silenzio-assenso", "tacitamente rinnovato", "preavviso di disdetta"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' prevede proroga tacita con termine di disdetta "
            "potenzialmente eccessivo → presunta VESSATORIA ai sensi dell'art. 33 co. 2 lett. h."
        ),
        "severity": "media",
        "article_ref": "art33_co2_h"
    },
    {
        "id": "syl_007",
        "name": "Foro esclusivo sfavorevole",
        "major_premise": (
            "Le clausole che attribuiscono la competenza esclusiva a un foro diverso da quello "
            "del consumatore, o che impongono un arbitrato non regolato dalla legge, sono "
            "vessatorie (art. 33 co. 2 lett. o)."
        ),
        "trigger_keywords": [
            "foro esclusivo", "tribunale di", "foro del venditore", "controversie devolute",
            "arbitrato obbligatorio", "competenza esclusiva"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' delinea un foro competente potenzialmente "
            "sfavorevole al consumatore → VESSATORIA ai sensi dell'art. 33 co. 2 lett. o."
        ),
        "severity": "alta",
        "article_ref": "art33_co2_o"
    },
    {
        "id": "syl_008",
        "name": "Variazione prezzo unilaterale",
        "major_premise": (
            "Le clausole che consentono al professionista di aumentare il prezzo senza che il "
            "consumatore possa recedere sono vessatorie (art. 33 co. 2 lett. l)."
        ),
        "trigger_keywords": [
            "aumento prezzo", "variazione tariffe", "adeguamento ISTAT", "revisione prezzi",
            "il prezzo potrà essere aggiornato", "modifica del corrispettivo"
        ],
        "conclusion_template": (
            "La clausola '{clause_text_short}' consente la variazione unilaterale del prezzo "
            "senza diritto di recesso → presunta VESSATORIA ai sensi dell'art. 33 co. 2 lett. l."
        ),
        "severity": "alta",
        "article_ref": "art33_co2_l"
    },
]
