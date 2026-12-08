# Poser une Question à l'Assistant

L'assistant NaturSQL a été conçu pour répondre à vos interrogations quotidiennes concernant les cours, les enseignants, les volumes horaires et les maquettes pédagogiques.

---

## Comment poser une question ?

1. Depuis l'espace de discussion, saisissez votre question en français courant dans le champ en bas de l'écran (*« Posez votre question sur les enseignements... »*).
2. Validez en appuyant sur la touche **Entrée** ou en cliquant sur le bouton d'envoi (`↑`).
3. L'assistant analyse votre demande, interroge la base de données en lecture seule, vérifie la cohérence des résultats et affiche sa réponse.

---

## Choisir son mode d'affichage (Avec SQL / Sans SQL)

Au-dessus de la conversation, deux boutons permettent d'adapter l'affichage en un clic, sans relancer la requête :

* **Mode « Avec SQL »** : affiche la requête SQL générée par transparence, la synthèse en français, l'indicateur de vérification (*« Réponse vérifiée : cohérente avec les données obtenues »*) et le tableau de résultats.
* **Mode « Sans SQL »** : masque le code SQL et les mentions techniques de contrôle pour ne garder que la réponse rédigée et le tableau de données. Ce mode est idéal pour un public non technique.

=== "Vue Avec SQL (complète)"

    ![Conversation en mode Avec SQL](../assets/screen/Chat_AvecSQL.png)

=== "Vue Sans SQL (simplifiée)"

    ![Conversation en mode Sans SQL](../assets/screen/Chat_SansSQL.png)

---

## Exporter les résultats en CSV

Dès qu'une réponse renvoie un tableau de résultats, le bouton **« Télécharger en CSV »** (en haut à droite de la zone de chat) devient actif. Cliquez dessus pour enregistrer les données sur votre ordinateur et les ouvrir directement dans Microsoft Excel ou LibreOffice Calc.

---

## Corriger une réponse (Feedback utilisateur)

Sous chaque réponse de l'assistant figurent deux icônes d'évaluation :

* **Pouce haut** : valide que la réponse correspond à votre besoin.
* **Pouce bas** : ouvre une barre de correction juste au-dessus du champ de saisie. Décrivez brièvement ce qui ne convient pas (ex. : *« Ne garde que les séances de TP »* ou *« Filtre sur l'année 2025-2026 »*), puis cliquez sur **« Corriger »**. L'assistant relance alors une génération corrigée en tenant compte de votre précision.

---

## Exemples de questions types

Voici quelques requêtes courantes que vous pouvez poser directement à NaturSQL :

=== "Affectation des enseignants"

    * *« Quels sont les enseignants de TP en informatique ? »*
    * *« Qui assure les cours magistraux de bases de données au semestre 2 ? »*
    * *« Combien d'enseignants y a-t-il au total ? »*

=== "Volumes horaires & Services"

    * *« Quel est le volume total d'heures de cours dispensé par M. Martin ? »*
    * *« Combien d'heures de TD sont prévues pour le module de système d'exploitation ? »*
    * *« Quel enseignant a le plus d'heures de TP programmées ce semestre ? »*

=== "Statuts & Vacataires"

    * *« Quels sont les enseignants ayant le statut de vacataire ? »*
    * *« Donne-moi les vacataires qui interviennent dans les matières du BUT 2. »*

=== "Maquettes & Modules"

    * *« Combien y a-t-il de modules au total ? »*
    * *« Quelles sont les matières enseignées au cours du semestre 1 ? »*
    * *« Quels sont les prérequis obligatoires pour suivre le module d'algorithmique avancée ? »*

---

## Comment fonctionne l'assistant en coulisses ?

Vous n'avez pas besoin de maîtriser la technique pour utiliser NaturSQL, mais voici les étapes exécutées automatiquement à chaque question :

```mermaid
sequenceDiagram
    autonumber
    actor User as Utilisateur
    participant Gradio as Interface Web
    participant LLM as Modèle IA (Ollama)
    participant BDD as Base de Données

    User->>Gradio: Pose sa question en français
    Gradio->>LLM: Transmet la question avec le schéma seul (sans données personnelles)
    LLM->>BDD: Génère, contrôle et exécute une requête SELECT en lecture seule
    BDD-->>LLM: Renvoie les lignes de résultats (50 max, timeout 3s)
    LLM-->>Gradio: Vérifie la cohérence et reformule en français clair
    Gradio-->>User: Affiche la synthèse, le tableau et active l'export CSV
```

1. **Compréhension** : le modèle IA analyse votre question à partir du seul schéma de la base.
2. **Contrôle et exécution sécurisée** : la requête est validée en lecture seule (`SELECT`), exécutée avec un délai maximal de 3 secondes et limitée à 50 lignes.
3. **Vérification et synthèse** : l'assistant vérifie que la réponse reste cohérente avec les données retournées, puis l'affiche en français clair.
