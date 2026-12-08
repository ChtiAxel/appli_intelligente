# Manuel d'Utilisation - NaturSQL

Bienvenue sur le guide d'utilisation de **NaturSQL**, votre assistant intelligent de consultation des données pédagogiques. Ce manuel a été conçu pour vous accompagner pas à pas dans la prise en main de l'application, sans aucun prérequis technique.

---

## Sommaire

1. [Présentation générale](#section-1)
2. [Lexique et définitions](#section-2)
3. [Accéder à l'application](#section-3)
4. [Guide pas à pas](#section-4)
   - [4.1 Créer un compte utilisateur](#section-4-1)
   - [4.2 Se connecter](#section-4-2)
   - [4.3 Découvrir l'interface et gérer son historique](#section-4-3)
   - [4.4 Poser une question, choisir l'affichage, exporter et corriger](#section-4-4)
   - [4.5 Gérer son profil, sa sécurité et ses données (RGPD)](#section-4-5)
   - [4.6 Se déconnecter](#section-4-6)
5. [Comment bien formuler ses questions ?](#section-5)
6. [Exemples de questions types](#section-6)
7. [Foire Aux Questions (FAQ) & Dépannage](#section-7)
8. [Assistance et contact](#section-8)

---

<a id="section-1"></a>
## 1. Présentation générale

**NaturSQL** est un outil en ligne intuitif conçu pour faciliter la recherche d'informations sur les enseignements, les enseignants, les volumes horaires et les maquettes pédagogiques de votre établissement.

Traditionnellement, l'accès à ces informations nécessite de maîtriser des outils informatiques complexes ou de manipuler de multiples tableurs. Grâce à NaturSQL, il vous suffit de **poser vos questions en français naturel**, comme vous le feriez avec un collègue, pour que l'assistant interroge la base officielle en lecture seule, vérifie la cohérence du résultat et vous restitue une synthèse claire accompagnée d'un tableau exportable en CSV.

---

<a id="section-2"></a>
## 2. Lexique et définitions

Pour faciliter votre lecture, voici quelques termes simples utilisés dans l'application :

* **Assistant intelligent :** module logiciel hébergé localement qui comprend une question en français courant et restitue la réponse correspondante.
* **Données pédagogiques :** ensemble des informations enregistrées concernant les cours, matières, enseignants, volumes horaires (CM, TD, TP) et prérequis.
* **Mode Avec SQL / Sans SQL :** option permettant d'afficher par transparence la requête technique générée ou de la masquer pour ne lire que la réponse en français et le tableau.
* **Export CSV :** format de fichier standard ouvrable directement dans Microsoft Excel ou LibreOffice Calc.
* **RGPD :** règlement européen sur la protection des données, garantissant votre consentement, la transparence des traitements et le droit à l'effacement de votre historique ou de votre compte.

---

<a id="section-3"></a>
## 3. Accéder à l'application

Pour utiliser NaturSQL, aucune installation n'est nécessaire sur votre poste :

1. Ouvrez un navigateur web récent (Google Chrome, Mozilla Firefox, Microsoft Edge ou Safari).
2. Saisissez dans la barre d'adresse le lien communiqué par votre administrateur (par exemple : `http://localhost:7860`).
3. Vérifiez en bas à droite les deux voyants d'état système :
   - **Base de données (MariaDB) :** doit être **En ligne** (voyant vert) pour vous connecter et accéder à votre historique.
   - **Serveur IA (Ollama) :** doit être **En ligne** (voyant vert) pour poser de nouvelles questions à l'assistant.

---

<a id="section-4"></a>
## 4. Guide pas à pas

<a id="section-4-1"></a>
### 4.1 Créer un compte utilisateur

Lors de votre première visite, vous devez vous enregistrer pour accéder au service :

1. Sur la page d'accueil, cliquez sur le lien **« Créer un compte »** situé sous le bouton de connexion.
2. Remplissez le formulaire :
   - **Prénom** (ex. : *Jean*) et **Nom** (ex. : *Dupont*).
   - **Mot de passe :** 8 caractères minimum, contenant au moins 1 majuscule, 1 chiffre et 1 caractère spécial. L'icône en forme d'œil permet d'afficher ou masquer votre saisie.
   - **Confirmer le mot de passe :** saisissez le même mot de passe.
3. Cochez la case obligatoire **« J'ai lu et j'accepte la politique de confidentialité et les CGU »** (consentement RGPD).
4. Cliquez sur **« S'inscrire »**.

![Formulaire d'inscription NaturSQL](docs/assets/screen/SignUp.png)

---

<a id="section-4-2"></a>
### 4.2 Se connecter

1. Sur le formulaire de connexion (**Sign In**), saisissez votre **Prénom**, votre **Nom** et votre **Mot de passe**.
2. Cliquez sur **« Se connecter »**.
3. Vous accédez directement à l'espace de discussion.

![Formulaire de connexion NaturSQL](docs/assets/screen/SignIn.png)

---

<a id="section-4-3"></a>
### 4.3 Découvrir l'interface et gérer son historique

L'interface principale est divisée en deux espaces :

* **Barre latérale (à gauche) :**
  - **« + Nouvelle conversation » :** démarre une nouvelle discussion vierge.
  - **Historique par période :** vos discussions sont classées automatiquement (*Aujourd'hui*, *7 derniers jours*, etc.). Cliquez sur un titre pour rouvrir la discussion.
  - **Menu « ⋯ » :** permet de **Renommer** ou **Supprimer** une conversation précise.
* **Barre supérieure :** le bouton **« Accueil »** masque ou réaffiche la barre latérale et ramène aux discussions ; le bouton **« Mon Profil »** ouvre votre espace personnel.

![Interface d'accueil et barre latérale NaturSQL](docs/assets/screen/Chat_Accueil.png)

---

<a id="section-4-4"></a>
### 4.4 Poser une question, choisir l'affichage, exporter et corriger

1. Saisissez votre question en français dans le champ en bas de l'écran et appuyez sur **Entrée** (ou cliquez sur `↑`).
2. Choisissez votre mode d'affichage en haut à gauche de la conversation :
   - **Avec SQL :** affiche la requête SQL générée, la synthèse en français, le contrôle de cohérence (*Réponse vérifiée*) et le tableau de données.
   - **Sans SQL :** masque le code SQL et les mentions techniques pour une lecture épurée.
3. **Exporter en CSV :** dès qu'un tableau est retourné, cliquez sur **« Télécharger en CSV »** (en haut à droite) pour l'ouvrir dans un tableur.
4. **Corriger une réponse (Feedback) :** sous chaque réponse, cliquez sur le **Pouce haut** pour valider ou sur le **Pouce bas** pour ouvrir la barre de correction, préciser votre attente et cliquer sur **« Corriger »**.

![Conversation en mode Avec SQL](docs/assets/screen/Chat_AvecSQL.png)

![Conversation en mode Sans SQL](docs/assets/screen/Chat_SansSQL.png)

---

<a id="section-4-5"></a>
### 4.5 Gérer son profil, sa sécurité et ses données (RGPD)

Depuis le bouton **« Mon Profil »** en haut à droite, vous accédez à une page unique regroupant :

1. **Synthèse du compte :** nom, identifiant, nombre de conversations, nombre de questions posées et date d'inscription.
2. **Informations personnelles :** modifiez votre prénom ou votre nom puis cliquez sur **« Enregistrer »** (ou **« Annuler »**).
3. **Activité récente :** cliquez sur une discussion récente pour la rouvrir, ou utilisez **« Effacer mon historique »** pour supprimer définitivement toutes vos conversations tout en conservant votre compte.
4. **Sécurité :** ouvrez **« Changer de mot de passe »** pour définir un nouveau mot de passe.
5. **Supprimer le compte (RGPD) :** cliquez sur **« Supprimer mon compte »** et confirmez avec votre mot de passe pour effacer définitivement votre compte et toutes vos données associées.

![Page de profil NaturSQL](docs/assets/screen/Profil.png)

---

<a id="section-4-6"></a>
### 4.6 Se déconnecter

Pour protéger la confidentialité de vos consultations lorsque vous quittez votre poste :

1. Cliquez sur **« Mon Profil »** en haut à droite.
2. Cliquez sur le bouton rouge **« Se déconnecter »** en haut à droite de la page de profil.

---

<a id="section-5"></a>
## 5. Comment bien formuler ses questions ?

* **Précisez le contexte :** mentionnez le nom de la matière, le type de cours (CM, TD, TP) ou l'année universitaire.
  - *Moins efficace :* « Qui donne des cours ? »
  - *Plus efficace :* « Quels enseignants interviennent en travaux pratiques (TP) d'informatique cette année ? »
* **Posez une question à la fois :** découpez les demandes complexes en deux questions successives.
* **Utilisez la boucle de correction :** si un filtre manque dans la réponse, cliquez sur le **Pouce bas** et précisez l'ajustement attendu avec **« Corriger »**.
* **Limites connues :** NaturSQL fonctionne uniquement en **lecture seule** (aucune modification de la base n'est possible), plafonne les résultats à **50 lignes** et les requêtes à **3 secondes**, et ne peut pas deviner des données non encore saisies.

---

<a id="section-6"></a>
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

<a id="section-7"></a>
## 7. Foire Aux Questions (FAQ) & Dépannage

### Le voyant « Serveur IA (Ollama) » est rouge (Indisponible) en bas de page.
> **Solution :** le serveur IA local n'est pas joignable (maintenance ou absence d'accès au réseau interne de l'IUT). Vous pouvez consulter votre historique, mais il faut attendre que le voyant repasse au vert pour poser de nouvelles questions.

### L'assistant ne trouve aucun résultat ou la réponse est incomplète.
> **Solution :** vérifiez l'orthographe des noms et matières, précisez l'année scolaire (ex. : *« 2024-2025 »*) ou cliquez sur le **Pouce bas** pour préciser le filtre attendu via **« Corriger »**.

### L'assistant bloque ma demande avec un message de sécurité.
> **Solution :** par mesure de protection des données, toute tentative de modification ou de suppression est bloquée automatiquement. Reformulez votre demande sous forme de simple consultation.

### Je n'arrive pas à me connecter ou à m'inscrire.
> **Solution :** utilisez bien votre **Prénom** et votre **Nom** (pas d'adresse e-mail), vérifiez la saisie grâce à l'icône œil et, lors de l'inscription, assurez-vous d'avoir coché la case RGPD et respecté les règles du mot de passe (8 caractères min., 1 majuscule, 1 chiffre, 1 caractère spécial).

---

<a id="section-8"></a>
## 8. Assistance et contact

Si vous rencontrez une difficulté non répertoriée dans ce manuel ou pour toute demande d'évolution :

* **Support pédagogique & technique :** `support-pedagogie@iut-calais.fr`
* **Équipe de développement :** Axel Nave, Raphaël Deroo, Rémy Rampelberghe, Noa Gaillard
* **Disponibilité :** du lundi au vendredi, de 8h30 à 17h30
