# Guide de Prise en Main

Ce guide vous accompagne pas à pas dans vos premiers pas sur **NaturSQL**. Aucun prérequis technique n'est nécessaire.

---

## 1. Accéder à l'application

NaturSQL est une application web accessible depuis n'importe quel navigateur récent (Google Chrome, Mozilla Firefox, Microsoft Edge ou Safari).

1. Entrez dans la barre d'adresse le lien communiqué par votre administrateur (ex. : `http://localhost:7860`).
2. L'écran de connexion s'affiche.
3. En bas à droite de la page, deux voyants indiquent en temps réel l'état des services :
   - **Base de données (MariaDB)** : doit être **En ligne** (voyant vert) pour vous connecter et consulter vos données.
   - **Serveur IA (Ollama)** : doit être **En ligne** (voyant vert) pour poser de nouvelles questions à l'assistant.

---

## 2. Créer son compte (Sign Up)

Lors de votre première visite, vous devez créer un compte utilisateur :

1. Sur l'écran d'accueil, cliquez sur le lien **« Créer un compte »** situé sous le bouton de connexion.
2. Remplissez le formulaire :
   - **Prénom** : votre prénom (ex. : *Jean*).
   - **Nom** : votre nom de famille (ex. : *Dupont*).
   - **Mot de passe** : au moins 8 caractères, incluant au minimum 1 majuscule, 1 chiffre et 1 caractère spécial. L'icône en forme d'œil à droite du champ permet d'afficher ou de masquer votre saisie.
   - **Confirmer le mot de passe** : saisissez le même mot de passe une seconde fois.
3. Cochez la case obligatoire **« J'ai lu et j'accepte la politique de confidentialité et les CGU »** (consentement RGPD).
4. Cliquez sur **« S'inscrire »**.
5. Un message confirme la création de votre compte et vous ramène sur l'écran de connexion.

![Formulaire d'inscription NaturSQL](../assets/screen/SignUp.png)

---

## 3. Se connecter (Sign In)

Une fois votre compte créé :

1. Saisissez votre **Prénom**, votre **Nom** et votre **Mot de passe** (avec l'icône œil disponible pour vérifier la saisie).
2. Cliquez sur **« Se connecter »**.
3. Vous accédez directement à l'espace de conversation.

![Formulaire de connexion NaturSQL](../assets/screen/SignIn.png)

---

## 4. Découvrir l'interface principale et l'historique

Une fois connecté, l'écran est organisé en trois zones :

* **La barre supérieure** : affiche votre nom au centre et deux boutons à droite (**Accueil** pour ouvrir/fermer la barre latérale ou revenir aux discussions, et **Mon Profil**).
* **La barre latérale (à gauche)** :
  - Le bouton **« + Nouvelle conversation »** démarre une discussion vierge.
  - Vos anciennes discussions sont regroupées automatiquement par période (*Aujourd'hui*, *7 derniers jours*, etc.). Cliquez sur une discussion pour la rouvrir.
  - Le menu **« ⋯ »** au bout de chaque ligne permet de **Renommer** ou **Supprimer** une discussion.
  - Les métriques de la discussion en cours (nombre de requêtes mesurées, total de tokens Ollama et temps moyen de traitement) y sont également affichées lorsqu'elles sont disponibles.
* **La zone de conversation (à droite)** :
  - En haut, le sélecteur **Avec SQL / Sans SQL** et le bouton **Télécharger en CSV** (actif dès qu'une réponse contient un tableau de données).
  - Au centre, la fenêtre d'échange avec l'assistant (chaque réponse indique aussi son temps de traitement et les tokens utilisés lorsqu'ils sont disponibles).
  - En bas, le champ de saisie et le bouton d'envoi (`↑`).

![Interface d'accueil et barre latérale NaturSQL](../assets/screen/Chat_Accueil.png)

---

## 5. Gérer son profil, sa sécurité et ses données (RGPD)

Cliquez sur **« Mon Profil »** en haut à droite pour ouvrir votre espace personnel. Il regroupe quatre sections sur une colonne :

1. **Synthèse du compte** : affiche vos initiales, votre nom, votre identifiant, le nombre de conversations, le nombre de questions posées et votre date d'inscription.
2. **Informations personnelles** : modifiez directement votre **Prénom** ou votre **Nom**, puis cliquez sur **« Enregistrer »** (ou **« Annuler »**). Ces informations servent aussi à votre connexion.
3. **Activité récente** : liste vos dernières discussions (cliquables pour les rouvrir). Le bouton **« Effacer mon historique »** permet de supprimer définitivement toutes vos discussions tout en conservant votre compte (une confirmation est demandée).
4. **Sécurité** : dépliez **« Changer de mot de passe »**, saisissez votre mot de passe actuel puis votre nouveau mot de passe (avec confirmation) et cliquez sur **« Mettre à jour le mot de passe »**.
5. **Supprimer le compte (RGPD)** : le bouton rouge **« Supprimer mon compte »** efface définitivement votre compte, vos conversations et l'ensemble de vos données associées après confirmation par mot de passe. Cette action est irréversible.

Pour revenir aux discussions, cliquez sur **« ← Retour aux conversations »** en haut à gauche.

![Page de profil NaturSQL](../assets/screen/Profil.png)

---

## 6. Se déconnecter

Pour sécuriser votre session lorsque vous quittez votre poste :

1. Cliquez sur **« Mon Profil »** en haut à droite.
2. Cliquez sur le bouton rouge **« Se déconnecter »** situé en haut à droite de la page de profil.
