# Bonnes Pratiques de Formulation

Pour obtenir les réponses les plus précises et rapides possibles de la part de l'assistant, quelques règles simples de formulation vous seront très utiles.

---

## 1. Préciser le contexte de la demande

La base contient plusieurs années scolaires, plusieurs formations et plusieurs semestres. Plus votre question est précise, plus le résultat est fiable.

| Formulation à éviter | Formulation recommandée |
| :--- | :--- |
| *« Quels cours il y a ? »* | *« Quelles sont les matières du semestre 1 pour l'année 2024-2025 ? »* |
| *« Qui fait le cours ? »* | *« Qui est l'enseignant responsable des CM d'algorithmique ? »* |
| *« Les heures de Dupont »* | *« Quel est le volume total d'heures de TP assuré par M. Dupont ? »* |

---

## 2. Découper les questions complexes

Si vous avez besoin de plusieurs informations distinctes, posez deux questions successives plutôt qu'une seule phrase trop longue.

* **Exemple complexe :** *« Donne-moi les enseignants de maths, leurs heures de TP, les prérequis du module et dis-moi si Martin est vacataire. »*
* **Approche recommandée :**
  1. *« Quels sont les enseignants de mathématiques et leur volume d'heures de TP ? »*
  2. *« M. Martin a-t-il le statut d'enseignant vacataire ? »*

---

## 3. Utiliser la boucle de correction si un détail manque

Si une réponse est proche de ce que vous cherchez mais qu'un filtre manque (mauvais type de séance, intitulé trop large, année différente), ne repartez pas de zéro : cliquez sur le **Pouce bas** sous la réponse, précisez l'ajustement attendu dans le champ de correction et cliquez sur **« Corriger »**.

---

## 4. Éviter les abréviations ambiguës

Privilégiez les intitulés officiels ou courants pour les types de cours : **« Cours Magistraux » (CM)**, **« Travaux Dirigés » (TD)**, **« Travaux Pratiques » (TP)**. Évitez le jargon interne informel qui n'apparaît pas dans les maquettes.

---

## 5. Adapter le mode d'affichage à votre besoin

Si vous n'avez pas besoin de consulter le code SQL technique, activez le mode **« Sans SQL »** en haut de la conversation pour ne garder que la réponse rédigée et le tableau de données.

---

## 6. Les limites à garder en tête

!!! warning "Ce que l'assistant ne peut pas faire"
    * **Inventer des informations absentes :** si une affectation n'est pas encore saisie dans la base pour un semestre à venir, l'assistant indique qu'aucun résultat n'a été trouvé.
    * **Modifier les données :** NaturSQL fonctionne strictement en **lecture seule**. Il ne peut ni modifier un service enseignant, ni ajouter ou supprimer une donnée pédagogique.
    * **Afficher plus de 50 lignes à la fois :** par mesure de performance, chaque requête est plafonnée à 50 lignes et à 3 secondes d'exécution. Pensez à filtrer par semestre, formation ou année si la liste est très longue.
    * **Répondre hors périmètre :** les questions sans lien avec les données pédagogiques de l'établissement ne peuvent pas être traitées.
