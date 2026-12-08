# NaturSQL : Assistant Intelligent de Données Pédagogiques

<div align="center">
  <img src="assets/logo.png" alt="Logo NaturSQL" width="120" class="off-glb" style="margin-bottom: 15px;" />
  <p><em>Interrogez vos maquettes, services enseignants et prérequis en français naturel.</em></p>
</div>

---

Bienvenue sur la documentation officielle de **NaturSQL**, la solution logicielle développée dans le cadre de la SAE Application Intelligente à l'IUT Littoral Côte d'Opale (Calais).

NaturSQL permet aux équipes pédagogiques (responsables de formation, secrétariats, enseignants) d'interroger une base de données relationnelle complexe sans aucune connaissance en programmation ni en langage SQL.

---

## Pourquoi NaturSQL ?

Dans un établissement d'enseignement supérieur, l'accès aux données pédagogiques (répartition des heures de CM/TD/TP, affectations des enseignants, maquettes des semestres, prérequis) repose souvent sur de multiples tableurs ou sur des requêtes manuelles réservées aux experts en bases de données.

**NaturSQL résout ce problème en combinant deux mondes :**

```mermaid
graph LR
    A["Utilisateur<br>(Question en français)"] --> B["Modèle IA<br>(Ollama LLM)"]
    B --> C["Base de Données<br>(MariaDB appia)"]
    C --> B
    B --> D["Réponse claire,<br>vérifiée et exportable"]
```

1. **La simplicité du langage courant** : posez votre question comme vous le feriez à un collègue (*« Quels sont les enseignants de TP en informatique cette année ? »*).
2. **La rigueur des données réelles** : l'assistant traduit votre demande en requête sécurisée en lecture seule, vérifie la cohérence du résultat et vous propose une synthèse claire accompagnée d'un tableau exportable en CSV.

---

## Fonctionnalités Principales

| Fonctionnalité | Description |
| :--- | :--- |
| **Interrogation en français** | Traduction instantanée de questions métiers en langage naturel vers la base de données, avec contrôle de cohérence. |
| **Affichage Avec SQL / Sans SQL** | Basculez en un clic entre la vue transparente (avec requête SQL et contrôle) et la vue simplifiée (texte et tableau uniquement). |
| **Export CSV** | Téléchargez directement les tableaux de résultats au format CSV pour les exploiter dans Excel ou LibreOffice Calc. |
| **Correction guidée (Feedback)** | Évaluez chaque réponse (Pouce haut / Pouce bas) et demandez une correction ciblée si un filtre ou un détail manque. |
| **Historique organisé** | Retrouvez vos discussions classées par période dans la barre latérale, renommez-les ou supprimez-les à tout moment. |
| **Profil & Conformité RGPD** | Consentement explicite à l'inscription, changement de mot de passe, effacement de l'historique et suppression définitive du compte. |
| **Statut système en temps réel** | Voyants en bas de page indiquant la disponibilité de la base de données (MariaDB) et du serveur IA (Ollama). |

---

## Navigation Rapide

* **[Télécharger le Manuel Utilisateur (PDF)](assets/MANUEL_UTILISATEUR.pdf)** : Version complète illustrée, prête à l'impression.
* **[Guide de Prise en Main](guide/prise-en-main.md)** : Création de compte, connexion, profil, historique et déconnexion.
* **[Poser une Question](guide/recherche.md)** : Utilisation du chat, modes d'affichage, export CSV, feedback et exemples concrets.
* **[Bonnes Pratiques](guide/bonnes-pratiques.md)** : Conseils de formulation et limites de l'assistant.
* **[Foire Aux Questions (FAQ)](guide/faq.md)** : Réponses aux questions courantes et dépannage.
* **[Architecture du Projet](projet/architecture.md)** : Détails techniques, sécurité et déploiement Docker.

---

## L'Équipe Projet

Ce projet est réalisé par les étudiants du BUT Informatique de Calais :

* **Axel NAVE**
* **Raphaël DEROO**
* **Rémy RAMPELBERGHE**
* **Noa GAILLARD**

**Liens utiles :**  
- [Dépôt GitHub du Projet](https://github.com/ChtiAxel/appli_intelligente)  
- [Tableau de bord Trello](https://trello.com/b/y17crC4E/saeappint)  
- [Maquettes Figma](https://www.figma.com/design/cfKw4rfIQzc63ogoopWKc4/AppliIntelligent?node-id=23-754)
