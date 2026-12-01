"""Portefeuille virtuel — argent fictif, vrais cours de bourse.
Chacun choisit un titre (action, indice, matière première...), indique un montant
fictif en euros, et compare ses gains avec les autres dans un classement commun.
Aucune transaction réelle : c'est une simulation ("paper trading").
"""
from datetime import datetime
import sqlite3

import pandas as pd
import streamlit as st
import yfinance as yf

DB_PATH = "investissements.db"


# ---------------- Données ----------------

def get_connexion():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def initialise_base():
    with get_connexion() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS investissements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pseudo TEXT NOT NULL,
                ticker TEXT NOT NULL,
                nom_affiche TEXT,
                euros_investis REAL NOT NULL,
                prix_investissement REAL NOT NULL,
                devise TEXT NOT NULL,
                taux_change_investissement REAL NOT NULL,
                parts REAL NOT NULL,
                date_investissement TEXT NOT NULL
            )
        """)


def rechercher_tickers(requete):
    """Recherche libre : utilise le moteur de recherche de yfinance si disponible,
    sinon traite directement l'entrée comme un ticker (ex: AAPL, MC.PA, GC=F)."""
    resultats = []
    try:
        recherche = yf.Search(requete, max_results=8)
        for q in recherche.quotes:
            symbole = q.get("symbol")
            nom = q.get("shortname") or q.get("longname") or symbole
            if symbole:
                resultats.append((symbole, nom))
    except Exception:
        pass
    if not resultats and requete:
        resultats.append((requete.upper().strip(), requete.upper().strip()))
    return resultats


def recupere_prix_et_devise(ticker):
    t = yf.Ticker(ticker)
    h = t.history(period="2d")
    if h.empty:
        return None
    prix = float(h["Close"].iloc[-1])
    try:
        devise = t.info.get("currency", "USD") or "USD"
    except Exception:
        devise = "USD"
    return prix, devise


def taux_vers_euro(devise):
    if devise == "EUR":
        return 1.0
    try:
        h = yf.Ticker(f"{devise}EUR=X").history(period="1d")
        if not h.empty:
            return float(h["Close"].iloc[-1])
    except Exception:
        pass
    return None


def etat_marche(ticker):
    if ticker.endswith("=F"):
        return "quasi continue"
    try:
        etat = yf.Ticker(ticker).info.get("marketState", "INCONNU")
    except Exception:
        return "inconnu"
    return {
        "REGULAR": "🟢 ouverte", "PRE": "pré-ouverture",
        "POST": "post-clôture", "POSTPOST": "post-clôture", "CLOSED": "🔴 fermée",
    }.get(etat, "inconnu")


# ---------------- Interface ----------------

st.set_page_config(page_title="Portefeuille virtuel", page_icon="📈", layout="wide")
st.title("📈 Portefeuille virtuel")
st.caption(
    "Argent fictif, cours réels. Aucune transaction réelle n'est effectuée : "
    "personne n'investit de vrai argent ici, c'est une simulation pour comparer qui "
    "aurait le mieux choisi. Information éducative, pas un conseil en investissement."
)

initialise_base()

onglet_investir, onglet_classement = st.tabs(["💰 Investir", "🏆 Classement"])

with onglet_investir:
    pseudo = st.text_input("Votre pseudo", max_chars=20, placeholder="ex: Eliott")
    requete = st.text_input(
        "Rechercher une action, un indice ou une matière première",
        placeholder="ex: Apple, LVMH, or, pétrole, CAC 40...",
    )

    choix_ticker = None
    if requete:
        resultats = rechercher_tickers(requete)
        if resultats:
            options = [f"{nom} ({symb})" for symb, nom in resultats]
            selection = st.selectbox("Résultat trouvé", options)
            choix_ticker = resultats[options.index(selection)][0]

    euros = st.number_input("Montant fictif investi (€)", min_value=1.0, value=100.0, step=10.0)

    if st.button("Investir", type="primary"):
        if not pseudo:
            st.warning("Indiquez un pseudo d'abord.")
        elif not choix_ticker:
            st.warning("Recherchez et sélectionnez un titre d'abord.")
        else:
            resultat_prix = recupere_prix_et_devise(choix_ticker)
            if resultat_prix is None:
                st.error("Impossible de récupérer le prix de ce titre. Vérifiez le nom ou le ticker.")
            else:
                prix, devise = resultat_prix
                taux = taux_vers_euro(devise)
                if taux is None:
                    st.error("Impossible de convertir la devise en euros pour le moment. Réessayez.")
                else:
                    parts = euros / (prix * taux)
                    with get_connexion() as conn:
                        conn.execute(
                            "INSERT INTO investissements (pseudo, ticker, nom_affiche, euros_investis, "
                            "prix_investissement, devise, taux_change_investissement, parts, "
                            "date_investissement) VALUES (?,?,?,?,?,?,?,?,?)",
                            (pseudo, choix_ticker, choix_ticker, euros, prix, devise, taux, parts,
                             datetime.now().isoformat()),
                        )
                    st.success(f"✅ {euros:.2f} € fictifs investis sur {choix_ticker} "
                               f"au prix de {prix:.2f} {devise}.")

with onglet_classement:
    if st.button("🔄 Actualiser les cours"):
        st.rerun()

    with get_connexion() as conn:
        df = pd.read_sql("SELECT * FROM investissements", conn)

    if df.empty:
        st.info("Personne n'a encore investi. Allez dans l'onglet « Investir » !")
    else:
        lignes = []
        for _, ligne in df.iterrows():
            resultat_prix = recupere_prix_et_devise(ligne["ticker"])
            if resultat_prix is None:
                continue
            prix_actuel, devise_actuelle = resultat_prix
            taux_actuel = taux_vers_euro(devise_actuelle) or ligne["taux_change_investissement"]
            valeur_actuelle = ligne["parts"] * prix_actuel * taux_actuel
            gain = valeur_actuelle - ligne["euros_investis"]
            gain_pct = (gain / ligne["euros_investis"]) * 100
            lignes.append({
                "Pseudo": ligne["pseudo"],
                "Titre": ligne["ticker"],
                "Investi (€)": round(ligne["euros_investis"], 2),
                "Valeur actuelle (€)": round(valeur_actuelle, 2),
                "Gain (€)": round(gain, 2),
                "Gain (%)": round(gain_pct, 2),
                "Bourse": etat_marche(ligne["ticker"]),
                "Depuis le": ligne["date_investissement"][:16].replace("T", " "),
            })

        if lignes:
            classement = pd.DataFrame(lignes).sort_values("Gain (%)", ascending=False)
            st.dataframe(classement, use_container_width=True, hide_index=True)

            titre_choisi = st.selectbox("📊 Voir le graphique d'un titre", classement["Titre"].unique())
            historique = yf.Ticker(titre_choisi).history(period="1mo")
            if not historique.empty:
                st.line_chart(historique["Close"])
        else:
            st.warning("Impossible de récupérer les cours actuels pour le moment. Réessayez.")
