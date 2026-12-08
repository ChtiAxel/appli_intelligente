# Documentation Utilisateur - NaturSQL

* **Version :** 2.0
* **Public cible :** Responsables pédagogiques, secrétariats, enseignants

## Sommaire
1. [Présentation générale](#1-presentation-generale)
2. [Lexique et définitions](#2-lexique-et-definitions)
3. [Accéder à l'application](#3-acceder-a-lapplication)
4. [Guide pas à pas](#4-guide-pas-a-pas)
   - [4.1 Créer un compte utilisateur](#41-creer-un-compte-utilisateur)
   - [4.2 Se connecter](#42-se-connecter)
   - [4.3 Découvrir l'interface et gérer son historique](#43-decouvrir-linterface-et-gerer-son-historique)
   - [4.4 Poser une question, choisir l'affichage, exporter et corriger](#44-poser-une-question-choisir-laffichage-exporter-et-corriger)
   - [4.5 Gérer son profil, sa sécurité et ses données (RGPD)](#45-gerer-son-profil-sa-securite-et-ses-donnees-rgpd)
   - [4.6 Se déconnecter](#46-se-deconnecter)
5. [Comment bien formuler ses questions ?](#5-comment-bien-formuler-ses-questions)
6. [Exemples de questions types](#6-exemples-de-questions-types)
7. [Foire Aux Questions (FAQ) & Dépannage](#7-foire-aux-questions-faq--depannage)
8. [Assistance et contact](#8-assistance-et-contact)

---

## 1. Présentation générale

**NaturSQL** est un outil en ligne intuitif conçu pour faciliter la recherche d'informations sur les enseignements, les enseignants, les volumes horaires et les maquettes pédagogiques de votre établissement.

Grâce à NaturSQL, il vous suffit de **poser vos questions en français naturel**, comme vous le feriez avec un collègue, pour que l'assistant interroge la base officielle en lecture seule, vérifie la cohérence du résultat et vous formule une synthèse claire accompagnée d'un tableau exportable en CSV.

---

## 2. Lexique et définitions

* **Assistant intelligent :** module logiciel hébergé localement qui comprend une question formulée en langage courant et restitue la réponse correspondante.
* **Données pédagogiques :** ensemble des informations enregistrées concernant les cours, matières, enseignants, volumes horaires (CM, TD, TP) et prérequis.
* **Mode Avec SQL / Sans SQL :** option en haut du chat permettant d'afficher la requête SQL par transparence ou de la masquer pour une lecture simplifiée.
* **Export CSV :** fichier de tableau ouvrable directement dans Microsoft Excel ou LibreOffice Calc.
* **RGPD :** cadre légal garantissant votre consentement à l'inscription, la transparence des traitements (*Registre des traitements Art. 30* en pied de page) et le droit à l'effacement de vos données.

---

## 3. Accéder à l'application

1. Ouvrez un navigateur web récent (Chrome, Firefox, Edge ou Safari).
2. Saisissez l'adresse de l'application (par exemple : `http://localhost:7860`).
3. En bas à droite de la page, deux voyants indiquent l'état des services :
   - **Base de données (MariaDB) :** doit être **En ligne** (vert) pour vous connecter.
   - **Serveur IA (Ollama) :** doit être **En ligne** (vert) pour poser de nouvelles questions.

---

## 4. Guide pas à pas

### 4.1 Créer un compte utilisateur

1. Sur l'écran d'accueil, cliquez sur **« Créer un compte »**.
2. Renseignez votre **Prénom**, votre **Nom** et choisissez un **Mot de passe** robuste (8 caractères minimum, 1 majuscule, 1 chiffre, 1 caractère spécial), puis confirmez-le. L'icône en forme d'œil permet d'afficher ou masquer votre saisie.
3. Cochez la case obligatoire **« J'ai lu et j'accepte la politique de confidentialité et les CGU »**.
4. Cliquez sur **« S'inscrire »**.

### 4.2 Se connecter

1. Sur le formulaire **Sign In**, saisissez votre **Prénom**, votre **Nom** et votre **Mot de passe**.
2. Cliquez sur **« Se connecter »** pour accéder à l'espace de conversation.

### 4.3 Découvrir l'interface et gérer son historique

* **Barre latérale (à gauche) :**
  - Cliquez sur **« + Nouvelle conversation »** pour démarrer un nouvel échange vierge.
  - Vos discussions sont classées par période (*Aujourd'hui*, *7 derniers jours*, etc.). Cliquez sur un titre pour la rouvrir.
  - Le menu **« ⋯ »** à droite d'une discussion permet de la **Renommer** ou de la **Supprimer**.
* **Barre supérieure :** le bouton **« Accueil »** masque/affiche la barre latérale ou ramène au chat ; **« Mon Profil »** ouvre votre espace personnel.

### 4.4 Poser une question, choisir l'affichage, exporter et corriger

1. Tapez votre question en français dans le champ en bas de l'écran et appuyez sur **Entrée** (ou cliquez sur `↑`).
2. **Bascule Avec SQL / Sans SQL :** en haut à gauche du chat, choisissez d'afficher ou de masquer la requête SQL et la mention technique de vérification.
3. **Télécharger en CSV :** dès qu'une réponse contient un tableau de données, ce bouton (en haut à droite) devient actif pour exporter les résultats.
4. **Feedback & correction :** sous chaque réponse, cliquez sur le **Pouce haut** pour valider ou sur le **Pouce bas** pour décrire ce qui ne va pas et cliquer sur **« Corriger »** afin de relancer une génération corrigée.

### 4.5 Gérer son profil, sa sécurité et ses données (RGPD)

Cliquez sur **« Mon Profil »** en haut à droite pour accéder à :
* **Synthèse du compte :** nombre de conversations, questions posées et date d'inscription.
* **Informations personnelles :** modification de votre Prénom et de votre Nom (**« Enregistrer »** / **« Annuler »**).
* **Activité récente :** accès rapide à vos dernières discussions et bouton **« Effacer mon historique »** (supprime les conversations tout en conservant le compte).
* **Sécurité :** panneau **« Changer de mot de passe »**.
* **Supprimer le compte (RGPD) :** bouton rouge **« Supprimer mon compte »** effaçant définitivement compte, conversations et données après confirmation par mot de passe.

### 4.6 Se déconnecter

Cliquez sur **« Mon Profil »** en haut à droite, puis sur le bouton rouge **« Se déconnecter »**.

---

## 5. Comment bien formuler ses questions ?

* **Soyez précis :** mentionnez la matière, le type de séance (CM, TD, TP) ou l'année scolaire.
* **Découpez les demandes complexes :** posez une question à la fois.
* **Utilisez la correction guidée :** cliquez sur le **Pouce bas** si un filtre manque pour affiner la réponse avec **« Corriger »**.
* **Limites :** lecture seule stricte (aucune modification possible), plafond de **50 lignes** et délai maximal de **3 secondes** par requête.

---

## 6. Exemples de questions types

| Thème recherché | Exemple de question à poser |
| :--- | :--- |
| **Affectation des enseignants** | *« Quels sont les enseignants de TP en informatique ? »* |
| **Effectifs** | *« Combien d'enseignants y a-t-il au total ? »* |
| **Volumes horaires** | *« Quel est le volume total d'heures de cours magistraux dispensé par M. Martin ? »* |
| **Enseignants vacataires** | *« Donne-moi la liste des enseignants vacataires intervenant au département. »* |
| **Maquettes et modules** | *« Combien y a-t-il de modules au total ? »* |
| **Prérequis pédagogiques** | *« Quels sont les prérequis nécessaires pour suivre le module d'algorithmique avancée ? »* |

---

## 7. Foire Aux Questions (FAQ) & Dépannage

**Q : Le voyant « Serveur IA (Ollama) » est rouge en bas de page.**  
**R :** Le serveur IA n'est pas joignable actuellement. Vous pouvez consulter votre historique, mais il faut attendre qu'il repasse au vert pour poser de nouvelles questions.

**Q : La réponse ne correspond pas tout à fait à mon besoin.**  
**R :** Cliquez sur le **Pouce bas** sous la réponse, précisez le détail attendu (matière exacte, année, type de cours) et cliquez sur **« Corriger »**.

**Q : L'assistant refuse d'exécuter ma demande avec un message d'erreur.**  
**R :** Par sécurité, seules les requêtes de consultation (`SELECT`) sont autorisées. Reformulez votre demande sous forme de question de recherche.

**Q : Comment exporter un tableau vers Excel ?**  
**R :** Cliquez sur le bouton **« Télécharger en CSV »** en haut à droite de la zone de conversation dès qu'un tableau est affiché.

**Q : Erreur lors de l'inscription ou de la connexion.**  
**R :** Connectez-vous avec votre **Prénom** et votre **Nom**. À l'inscription, cochez la case RGPD et utilisez un mot de passe d'au moins 8 caractères avec 1 majuscule, 1 chiffre et 1 caractère spécial.

---

## 8. Assistance et contact

* **Support pédagogique & technique :** `support-pedagogie@iut-calais.fr`
* **Équipe de développement :** Axel Nave, Raphaël Deroo, Rémy Rampelberghe, Noa Gaillard
* **Disponibilité :** du lundi au vendredi, de 8h30 à 17h30
