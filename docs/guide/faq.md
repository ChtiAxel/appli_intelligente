# Foire Aux Questions (FAQ) & Dépannage

Retrouvez ici les réponses aux questions les plus fréquentes ainsi que la marche à suivre en cas de difficulté lors de l'utilisation de NaturSQL.

---

## Questions Générales

??? question "Comment fonctionne NaturSQL sans que j'aie besoin de connaître le SQL ?"
    NaturSQL s'appuie sur un modèle d'intelligence artificielle hébergé localement. Il analyse votre question en français à partir du schéma de la base, génère et contrôle automatiquement une requête en lecture seule, l'exécute puis vous restitue une réponse claire et un tableau exportable en CSV. Si vous ne souhaitez pas voir le SQL, basculez simplement sur le mode **« Sans SQL »**.

??? question "Mes questions ou données personnelles sont-elles envoyées sur des serveurs externes ?"
    Non. Le modèle d'intelligence artificielle (Ollama) et la base de données (MariaDB) fonctionnent sur l'infrastructure locale de l'établissement. Aucune donnée n'est envoyée vers un service cloud tiers. Vous pouvez consulter le détail des traitements dans la rubrique **Légal** en bas de page (*Politique de confidentialité* et *Registre des traitements Art. 30*).

??? question "Comment exporter un tableau de résultats vers Excel ?"
    Dès que l'assistant affiche un tableau de données, le bouton **« Télécharger en CSV »** en haut à droite de la zone de conversation devient cliquable. Le fichier téléchargé s'ouvre directement dans Excel ou LibreOffice Calc.

---

## Dépannage & Erreurs Courantes

??? failure "Le voyant « Serveur IA (Ollama) » est rouge (Indisponible) en bas de page"
    Cela signifie que le serveur d'intelligence artificielle n'est pas joignable depuis votre poste (serveur éteint, maintenance ou absence d'accès au réseau interne de l'IUT). Vous pouvez toujours vous connecter et consulter vos anciennes conversations, mais il ne sera pas possible de générer de nouvelles réponses tant que le voyant n'est pas repassé au vert.

??? failure "La réponse de l'assistant ne correspond pas exactement à ma demande"
    Cliquez sur le **Pouce bas** situé juste sous la réponse de l'assistant. Un champ de correction apparaît en bas de l'écran : précisez ce qu'il faut ajuster (par exemple le nom exact d'un cours ou le type de séance) puis cliquez sur **« Corriger »** pour relancer une génération corrigée.

??? failure "L'assistant affiche une erreur SQL ou refuse d'exécuter ma demande"
    Par sécurité stricte, NaturSQL bloque automatiquement toute requête contenant plusieurs instructions ou tentant de modifier ou supprimer des données (seule la lecture `SELECT` est autorisée). Reformulez simplement votre question sous forme de consultation.

??? failure "L'assistant indique qu'il n'a trouvé aucun résultat"
    1. **Vérifiez l'orthographe** du nom de l'enseignant ou de l'intitulé de la matière.
    2. **Précisez l'année scolaire** (ex. : *« pour l'année 2024-2025 »*).
    3. **Élargissez la formulation** en évitant les abréviations trop spécifiques.

??? failure "Erreur de connexion ou d'inscription"
    * À la connexion, saisissez bien votre **Prénom** et votre **Nom** dans les champs prévus (et non une adresse e-mail).
    * À l'inscription, vérifiez que votre mot de passe comporte au moins **8 caractères, 1 majuscule, 1 chiffre et 1 caractère spécial**, et que la case de consentement **RGPD** est cochée.
    * Utilisez l'icône en forme d'œil dans le champ mot de passe pour vérifier votre saisie.

??? failure "Comment changer mon mot de passe, effacer mon historique ou supprimer mon compte ?"
    Toutes ces actions sont centralisées dans **« Mon Profil »** (en haut à droite) :
    * **Effacer l'historique** : panneau *Activité récente* -> **« Effacer mon historique »** (conserve votre compte).
    * **Changer de mot de passe** : panneau *Sécurité* -> **« Changer de mot de passe »**.
    * **Supprimer définitivement le compte (RGPD)** : panneau rouge *Supprimer le compte* -> **« Supprimer mon compte »** (confirmation par mot de passe requise).

??? failure "La réponse met du temps à arriver ou affiche un délai dépassé"
    * Une requête SQL est volontairement limitée à **3 secondes** d'exécution et **50 lignes** retournées pour préserver les performances du serveur.
    * Si la question porte sur un volume très large, précisez un semestre, une formation ou une année scolaire.

---

## Support & Assistance

Si vous rencontrez une difficulté non répertoriée dans cette page ou souhaitez signaler une anomalie :

* **Email d'assistance pédagogique** : `support-pedagogie@iut-calais.fr`
* **Équipe de développement** :
  * Axel NAVE
  * Raphaël DEROO
  * Rémy RAMPELBERGHE
  * Noa GAILLARD
* **Plages de disponibilité** : du lundi au vendredi, de 8h30 à 17h30
