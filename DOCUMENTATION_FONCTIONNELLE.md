# Documentation fonctionnelle et ML de NetAutoML

## 1. Objectif du projet

NetAutoML est une application de supervision et d'automatisation d'un réseau virtuel GNS3.

Elle permet de :

- synchroniser les équipements d'un projet GNS3 ;
- afficher la topologie réelle, les nœuds, les liens et leurs états ;
- construire un inventaire des équipements ;
- scanner une adresse IP ou un réseau CIDR ;
- exécuter des commandes sur les consoles Telnet GNS3 ;
- suivre les anomalies déjà observées ;
- estimer les risques futurs ;
- générer un rapport PDF téléchargeable.

L'application contient deux parties :

- `frontend/` : interface React, TypeScript et Vite ;
- `backend/` : API FastAPI, SQLAlchemy et SQLite.

La base principale est `backend/netautoml.db`.

---

## 2. Flux général des données

```text
GNS3 API
  |-- projets
  |-- nœuds
  |-- liens
  |-- consoles Telnet
  v
Backend FastAPI
  |-- synchronisation et inventaire
  |-- scanner réseau
  |-- exécution Telnet
  |-- détection d'anomalies
  |-- prévisions
  |-- génération PDF
  v
SQLite
  |-- devices
  |-- network_scans / scan_results
  |-- operation_logs
  |-- ssh_command_logs (historique des commandes, malgré le nom historique)
  v
Frontend React
```

---

## 3. Tableau de bord

Le tableau de bord appelle `GET /api/v1/dashboard` toutes les cinq secondes.

Il affiche :

- le nombre total d'équipements ;
- les équipements en ligne, hors ligne ou en alerte ;
- le nombre de scans ;
- les opérations récentes ;
- les équipements ayant les scores de risque les plus élevés ;
- le CPU et la mémoire de la machine qui exécute FastAPI ;
- le nombre d'interfaces réseau actives ;
- le trafic entrant et sortant réel en Kbit/s.

La télémétrie système est mesurée avec `psutil`. La courbe de trafic conserve en mémoire les 30 derniers échantillons. Cet historique est perdu lorsque le backend redémarre.

La topologie est chargée depuis `GET /api/v1/gns3/topology`. Les positions affichées sont les coordonnées `x` et `y` enregistrées dans le projet GNS3.

---

## 4. Synchronisation GNS3 et inventaire

Le bouton « Synchroniser depuis GNS3 » appelle :

```http
POST /api/v1/gns3/sync
```

La synchronisation :

1. sélectionne le projet nommé `NetAutoLm` ;
2. récupère ses nœuds avec l'API GNS3 ;
3. associe les types GNS3 aux types fonctionnels `Router`, `Switch` ou `Host` ;
4. convertit les états `started/running` en `online` et `stopped/suspended` en `offline` ;
5. enregistre l'hôte et le port de la console Telnet ;
6. ajoute ou met à jour les équipements dans SQLite ;
7. retire de l'inventaire les équipements qui n'existent plus dans la topologie synchronisée.

Les adresses de console GNS3 ne sont pas utilisées comme adresses IP de gestion. Plusieurs nœuds peuvent partager le même serveur de calcul GNS3.

Certaines IP sont actuellement fournies par `TOPO_IP_MAP` dans `web/app/services/gns3.py`. Pour une découverte entièrement automatique, il faudra récupérer les IP depuis les systèmes invités ou une source de configuration.

---

## 5. Supervision et scans réseau

Le lancement d'un scan utilise :

```http
POST /api/v1/scans/start
GET  /api/v1/scans/stream/{scan_id}
GET  /api/v1/scans/{scan_id}
```

Le premier endpoint crée le scan. Le deuxième diffuse sa progression avec Server-Sent Events. Le troisième retourne les résultats enregistrés.

Le scanner accepte :

- une adresse IPv4 ou IPv6 ;
- un réseau CIDR ;
- au maximum 4096 adresses par lancement.

Si l'exécutable Nmap est absent, un scanner natif est utilisé. Il effectue :

- un ping ;
- des connexions concurrentes sur les ports courants ;
- une identification heuristique simple du système selon les ports ouverts ;
- une résolution du nom d'hôte lorsque cela est possible.

Ce scanner natif ne remplace pas toutes les fonctions de Nmap. La détection d'OS et du constructeur reste approximative sans Nmap et sans information MAC.

---

## 6. Configuration par Telnet

La page Configuration utilise les consoles Telnet exposées par GNS3.

Lors de la synchronisation, chaque équipement reçoit :

- `telnet_host` : serveur qui héberge la console ;
- `telnet_port` : port de console du nœud.

Le backend ouvre une connexion Telnet, lit la bannière, répond éventuellement aux invites d'authentification, envoie les commandes une par une et enregistre la transcription.

Le mode simulation n'envoie aucune commande. Il produit uniquement un aperçu des changements demandés.

Important : Telnet n'est pas chiffré. Cette méthode est acceptable pour un laboratoire GNS3 local, mais elle n'est pas recommandée pour un réseau de production. En production, il faut privilégier SSH avec gestion sécurisée des secrets.

---

## 7. Anomalies : problèmes déjà observés

La page Anomalies répond à la question :

> Qu'est-ce qui est déjà anormal ou en échec maintenant ?

Elle utilise :

- les statuts actuels des équipements ;
- les scores `risk_score` enregistrés ;
- les événements `warning`, `critical` et `failed` de `operation_logs`.

Un clic sur une anomalie affiche :

- l'événement complet ;
- l'équipement identifié dans la description ;
- un diagnostic probable ;
- des étapes de résolution ;
- des commandes de vérification adaptées.

Les propositions sont des règles de diagnostic. Elles ne sont pas exécutées automatiquement.

---

## 8. Détection ML des anomalies

### 8.1 Type d'apprentissage

Le modèle utilisé est `IsolationForest` de scikit-learn.

Il s'agit d'un algorithme d'apprentissage non supervisé :

- il n'utilise pas de colonne cible comme `panne = oui/non` ;
- il n'a pas besoin d'exemples préalablement étiquetés ;
- il recherche les équipements dont les caractéristiques sont différentes de celles du groupe.

Ce n'est donc pas un modèle supervisé de classification, ni un réseau de neurones, ni un modèle AutoML complet.

### 8.2 Variables utilisées

Pour chaque équipement, le service construit actuellement quatre variables :

1. le `risk_score` normalisé entre 0 et 1 ;
2. le statut converti en valeur numérique ;
3. le type d'équipement converti en valeur numérique ;
4. un indicateur signalant les routeurs et pare-feu.

Le code se trouve dans :

```text
backend/app/services/anomaly_ml.py
```

### 8.3 Condition d'utilisation

Isolation Forest est utilisé seulement lorsqu'au moins six équipements sont disponibles et que scikit-learn est installé.

Dans le cas contraire, l'application utilise un score heuristique fondé sur :

- le score de risque précédent ;
- le statut actuel ;
- le type d'équipement.

### 8.4 Interprétation du score

Après normalisation, un score entre 0 et 100 est produit :

- moins de 50 : information, pas d'anomalie importante ;
- de 50 à 69,99 : avertissement ;
- 70 et plus : critique.

Le score est enregistré dans `Device.risk_score`. Les résultats importants créent aussi une entrée dans `operation_logs`.

### 8.5 Limites scientifiques actuelles

Le modèle actuel est un prototype académique et non un modèle de panne validé en production.

Ses limites principales sont :

- très peu de variables d'entrée ;
- absence de séries temporelles persistantes de CPU, mémoire, latence et erreurs d'interfaces ;
- absence de données étiquetées indiquant les pannes réelles ;
- absence de séparation entraînement/test ;
- absence de métriques comme précision, rappel, F1-score et taux de faux positifs ;
- Isolation Forest détecte des différences, mais ne prouve pas qu'une panne va se produire.

Il faut donc interpréter le résultat comme un indicateur de risque, pas comme une certitude.

---

## 9. Prédictions ML supervisées

La page Prédictions répond à une autre question :

> Quel équipement risque de se dégrader dans le futur et dans quel délai ?

Elle entraîne un `RandomForestClassifier` sur des fenêtres temporelles réelles issues des journaux. Pour chaque équipement et chaque instant historique, les variables contiennent uniquement les événements antérieurs. La cible vaut `1` si une anomalie `warning`, `critical` ou `failed` liée à l'équipement apparaît pendant l'heure suivante, sinon `0`.

Les onze variables comprennent les incidents et succès liés sur sept jours, les incidents globaux sur 24 heures, le temps depuis la dernière activité, le type d'équipement encodé et l'heure cyclique. `predict_proba` fournit ensuite la probabilité ML d'une anomalie dans l'heure suivante.

Le modèle utilise 300 arbres, une profondeur maximale de 8, une pondération équilibrée des classes et une graine fixe. Les 20 % les plus récents sont réservés à une validation chronologique avant l'entraînement final.

### Point essentiel

La prédiction ne contient plus de score heuristique. Si le nombre de cas positifs et négatifs est insuffisant, l'application refuse d'inventer un résultat et affiche « historique ML insuffisant ».

---

## 10. Comment construire une vraie prédiction supervisée

Pour transformer la page Prédictions en véritable modèle prédictif, il faut enregistrer régulièrement des mesures historiques comme :

- CPU et mémoire par équipement ;
- latence et perte de paquets ;
- erreurs, drops et utilisation des interfaces ;
- changements de configuration ;
- uptime et redémarrages ;
- nombre d'alertes dans les dernières heures ;
- état futur observé : panne dans 24 h, panne dans 72 h ou aucune panne.

Il faut ensuite :

1. construire un jeu de données temporel ;
2. créer une cible étiquetée, par exemple `failure_within_24h` ;
3. séparer les données chronologiquement en entraînement, validation et test ;
4. entraîner un modèle comme Random Forest, XGBoost ou LightGBM ;
5. mesurer précision, rappel, F1-score, ROC-AUC et faux positifs ;
6. calibrer les probabilités ;
7. versionner le modèle et ses variables ;
8. surveiller la dérive des données après déploiement.

Pour une prévision continue de métriques, des modèles temporels comme Prophet, ARIMA, LSTM ou Temporal Fusion Transformer peuvent être étudiés, mais ils nécessitent beaucoup plus d'historique.

---

## 11. Rapports PDF

La page Rapports appelle :

```http
GET /api/v1/reports/pdf
```

Le PDF est généré avec ReportLab et contient :

- les indicateurs principaux ;
- l'inventaire ;
- les consoles Telnet ;
- les scans ;
- les opérations récentes ;
- la période sélectionnée ;
- les numéros de page.

Le fichier est généré à la demande et téléchargé par le navigateur.

---

## 12. Lancement du projet

Backend :

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Frontend :

```powershell
cd frontend
npm.cmd run dev
```

Application :

```text
http://127.0.0.1:5173
```

API FastAPI :

```text
http://127.0.0.1:8000
```

Serveur GNS3 attendu :

```text
http://127.0.0.1:3080/v2
```

---

## 13. Résumé ML

| Fonction | Méthode actuelle | Apprentissage |
|---|---|---|
| Détection d'anomalies | Isolation Forest si possible, sinon règles heuristiques | Non supervisé pour Isolation Forest |
| Score de secours | Formule basée sur risque, statut et type | Aucun apprentissage |
| Prévision à 1 h | Random Forest entraînée sur des fenêtres historiques étiquetées | Supervisé binaire |
| Recommandations de correction | Règles selon le type d'événement et d'équipement | Aucun apprentissage |

En conclusion, NetAutoML utilise Isolation Forest pour détecter les états atypiques actuels et une Random Forest supervisée distincte pour prédire une anomalie future à partir de l'historique daté.

---

## 14. Présentation générale à donner au jury

### 14.1 Phrase de présentation courte

Vous pouvez présenter le projet ainsi :

> NetAutoML est une plateforme web de supervision et d'automatisation pour un laboratoire réseau GNS3. Elle centralise la topologie, l'inventaire, les scans, la configuration Telnet, les anomalies, les prévisions de maintenance et les rapports PDF. Une composante d'apprentissage non supervisé aide à identifier les équipements dont le comportement est atypique.

### 14.2 Problème traité

Dans un réseau composé de plusieurs routeurs, switches, serveurs et hôtes, l'administrateur doit souvent utiliser plusieurs outils :

- GNS3 pour construire et démarrer la topologie ;
- la console de chaque équipement pour configurer le réseau ;
- des commandes séparées pour tester la connectivité ;
- des fichiers ou tableaux pour suivre l'inventaire ;
- des journaux différents pour rechercher les erreurs ;
- des scripts spécifiques pour produire des rapports.

Cette fragmentation augmente le temps de diagnostic et le risque d'erreur humaine.

NetAutoML propose une interface unique qui relie ces tâches. Le système ne remplace pas GNS3 : il utilise son API et ses consoles pour offrir une couche de supervision et d'automatisation au-dessus du laboratoire.

### 14.3 Valeur ajoutée

La valeur ajoutée du projet repose sur cinq points :

1. **Centralisation** : l'administrateur consulte le réseau depuis une seule application.
2. **Automatisation** : la synchronisation et les commandes groupées évitent les opérations répétitives.
3. **Traçabilité** : les scans, commandes et anomalies sont enregistrés.
4. **Aide à la décision** : les scores de risque et les recommandations permettent de prioriser les interventions.
5. **Documentation** : les rapports PDF fournissent une synthèse partageable.

---

## 15. Architecture technique détaillée

### 15.1 Frontend React

Le frontend est une Single Page Application. Le changement de page se fait avec un état React nommé `activeTab`, sans recharger entièrement le navigateur.

Chaque grande fonctionnalité possède un composant :

| Composant | Responsabilité |
|---|---|
| `Dashboard.tsx` | Indicateurs, topologie, ressources et trafic |
| `Inventory.tsx` | Synchronisation et affichage de l'inventaire |
| `Scans.tsx` | Lancement, progression et résultats des scans |
| `SSHConfig.tsx` | Configuration Telnet et historique des commandes |
| `Anomalies.tsx` | Événements anormaux observés et diagnostic |
| `Predictions.tsx` | Estimation des risques futurs et maintenance préventive |
| `Reports.tsx` | Filtres, statistiques et téléchargement PDF |

Le frontend utilise `fetch` pour appeler les endpoints `/api/v1/...`. En développement, Vite transfère les requêtes `/api` vers FastAPI sur le port 8000. Cela évite de coder l'adresse du backend dans chaque composant.

### 15.2 Backend FastAPI

FastAPI expose une API REST. Il a été choisi pour :

- sa simplicité avec Python ;
- sa validation automatique avec Pydantic ;
- sa documentation OpenAPI ;
- sa prise en charge des fonctions asynchrones ;
- son intégration avec les bibliothèques ML Python.

Les endpoints sont organisés par domaine :

| Préfixe | Domaine |
|---|---|
| `/api/v1/dashboard` | Synthèse de la plateforme |
| `/api/v1/devices` | Inventaire |
| `/api/v1/gns3` | Topologie et synchronisation GNS3 |
| `/api/v1/scans` | Découverte réseau |
| `/api/v1/ssh` | Templates, commandes et historique ; le nom est historique, l'exécution actuelle utilise Telnet |
| `/api/v1/ml` | Anomalies et prévisions |
| `/api/v1/reports` | Données et génération PDF |

### 15.3 Base SQLite et SQLAlchemy

SQLAlchemy transforme les objets Python en lignes de base de données.

Principales tables :

| Table | Contenu |
|---|---|
| `devices` | Inventaire, statut, risque, IP et console Telnet |
| `network_scans` | Informations générales de chaque scan |
| `scan_results` | Hôtes trouvés, ports et système estimé |
| `operation_logs` | Événements système, erreurs, anomalies et configurations |
| `ssh_command_logs` | Commandes et sorties de console ; nom conservé pour compatibilité |
| `config_templates` | Modèles de commandes paramétrables |

SQLite convient au prototype parce qu'il ne nécessite pas de serveur de base de données. Pour plusieurs utilisateurs ou un déploiement distribué, PostgreSQL serait préférable.

### 15.4 API GNS3

L'application communique avec GNS3 sur `http://127.0.0.1:3080/v2`.

Exemples de ressources interrogées :

```text
GET /v2/projects
GET /v2/projects/{project_id}/nodes
GET /v2/projects/{project_id}/links
```

Pour chaque nœud, GNS3 fournit notamment :

- un identifiant unique ;
- un nom ;
- un type ;
- un statut ;
- une position graphique ;
- un hôte et un port de console.

Les liens contiennent les identifiants des deux nœuds connectés. React utilise ces identifiants pour dessiner les lignes entre les nœuds.

---

## 16. Explication écran par écran pour la démonstration

### 16.1 Dashboard

Commencez la démonstration par le tableau de bord.

Expliquez que les cartes du haut donnent une vue rapide de la santé du réseau. La disponibilité est calculée ainsi :

```text
disponibilité = équipements en ligne / nombre total d'équipements × 100
```

La topologie n'est pas une image statique. Les noms, positions, états et connexions viennent de l'API GNS3.

Les jauges CPU et mémoire décrivent la machine qui héberge le backend, pas les routeurs GNS3. Le trafic correspond également aux compteurs réseau de cette machine. Cette précision est importante pour ne pas présenter ces valeurs comme de la télémétrie SNMP des routeurs.

### 16.2 Inventaire

Cliquez sur « Synchroniser depuis GNS3 ».

Expliquez que l'application compare les nœuds reçus de GNS3 avec la table `devices` :

- un nouveau nom produit une insertion ;
- un nom existant produit une mise à jour ;
- un équipement absent de la topologie est supprimé de l'inventaire synchronisé.

Les badges colorés facilitent l'identification visuelle des routeurs, switches et hôtes.

### 16.3 Supervision

Utilisez d'abord une adresse unique avant un sous-réseau.

Exemple :

```text
127.0.0.1
```

Puis, dans un environnement GNS3 configuré :

```text
192.168.10.0/24
```

La progression est transmise en temps réel avec Server-Sent Events. Contrairement au polling classique, le serveur peut envoyer plusieurs mises à jour sur une seule connexion HTTP.

Les résultats distinguent :

- l'adresse IP ;
- le nom d'hôte ;
- le système estimé ;
- les ports ouverts ;
- l'association éventuelle avec l'inventaire.

### 16.4 Configuration Telnet

Sélectionnez un VPCS, par exemple PC1, puis envoyez une commande de lecture :

```text
show ip
```

Cette commande permet une démonstration sûre parce qu'elle ne modifie pas la configuration.

Le backend :

1. récupère `telnet_host` et `telnet_port` ;
2. ouvre la console ;
3. lit la bannière ;
4. envoie la commande ;
5. attend la réponse ;
6. retourne et enregistre la transcription.

Le mode simulation doit être montré avant une configuration groupée. Il affiche les commandes proposées sans les exécuter.

### 16.5 Anomalies

Expliquez qu'une anomalie correspond à une information déjà disponible : échec de commande, scan échoué, équipement hors ligne ou score ML élevé.

En cliquant sur une ligne, le système associe l'événement à un équipement en recherchant son nom ou son IP dans le message. Il sélectionne ensuite un diagnostic et des commandes de vérification selon le type d'événement.

Ces recommandations sont une aide. Elles ne sont pas appliquées automatiquement, car une correction réseau peut provoquer une interruption de service.

### 16.6 Prédictions

Expliquez immédiatement la différence :

```text
Anomalie   = observation présente ou passée.
Prédiction = estimation d'un état futur.
```

La page affiche trois horizons :

- intervention probable sous 24 heures ;
- surveillance sous 72 heures ;
- stabilité attendue sur sept jours.

Cliquez sur un équipement pour montrer les signaux utilisés et l'action de maintenance recommandée.

### 16.7 Rapports

Choisissez éventuellement une période, puis cliquez sur « Télécharger PDF ».

Le PDF n'est pas un fichier statique. FastAPI interroge la base au moment de la demande, construit les tableaux avec ReportLab et renvoie le fichier au navigateur.

---

## 17. Isolation Forest expliqué simplement

### 17.1 Intuition

Isolation Forest repose sur l'idée qu'une observation anormale est généralement plus facile à isoler qu'une observation normale.

Imaginez plusieurs équipements qui ont des caractéristiques proches. Pour séparer un équipement normal des autres, il faut souvent plusieurs divisions. Un équipement très différent peut être isolé en seulement quelques divisions.

L'algorithme crée plusieurs arbres aléatoires. Dans chaque arbre :

1. une variable est choisie aléatoirement ;
2. une valeur de séparation est choisie ;
3. les observations sont divisées ;
4. l'opération continue jusqu'à isoler les observations.

Un chemin court dans les arbres indique une observation facile à isoler et donc potentiellement anormale.

### 17.2 Notion de score

Isolation Forest calcule un score à partir de la longueur moyenne des chemins dans les arbres.

Sans entrer dans tous les détails mathématiques, l'idée est :

```text
chemin court  -> équipement isolé rapidement -> anomalie probable
chemin long   -> équipement proche du groupe  -> comportement plus normal
```

Dans le projet, `decision_function` produit d'abord une valeur où une grande valeur signifie un comportement plus normal. Le code inverse et normalise ensuite cette valeur pour obtenir un risque entre 0 et 100.

### 17.3 Pourquoi un apprentissage non supervisé ?

Un modèle supervisé nécessite des exemples étiquetés :

```text
équipement A à 10h00 -> panne dans les 24 heures
équipement B à 10h00 -> aucune panne
```

Le projet ne possède pas encore suffisamment de pannes historiques étiquetées. L'apprentissage non supervisé est donc un choix logique pour un premier prototype : il peut signaler les comportements atypiques sans cible connue.

### 17.4 Ce que signifie « entraînement » ici

Lorsqu'on appelle l'analyse ML :

1. les équipements sont lus depuis SQLite ;
2. leurs variables sont converties en matrice numérique `X` ;
3. `IsolationForest.fit(X)` construit les arbres ;
4. `decision_function(X)` mesure le caractère normal ou atypique ;
5. les valeurs sont converties en scores de risque ;
6. les scores sont enregistrés.

Le modèle est actuellement réentraîné sur les données présentes au moment de l'appel. Il n'est pas sauvegardé dans un fichier `.pkl` ou `.joblib`.

### 17.5 Exemple de variables

Supposons deux équipements :

```text
R1 : risque=80, statut=critical, type=Router
PC1: risque=5,  statut=online,   type=Host
```

Après conversion simplifiée :

```text
R1  -> [0,80 ; 1,00 ; 0,40 ; 1,00]
PC1 -> [0,05 ; 0,30 ; 0,10 ; 0,00]
```

Si la majorité des équipements ressemble à PC1, R1 sera isolé plus rapidement et recevra un score d'anomalie plus élevé.

### 17.6 Limite liée à la taille du réseau

Avec neuf équipements, le jeu de données reste très petit. Isolation Forest peut fonctionner, mais la stabilité statistique est limitée. Un équipement peut paraître atypique simplement parce que son type est minoritaire.

Pour améliorer la qualité, il faudrait accumuler des mesures dans le temps. Par exemple, neuf équipements observés toutes les cinq minutes pendant trente jours produiraient beaucoup plus d'exemples.

---

## 18. Calcul détaillé de la prévision future

### 18.1 Construction du jeu d'apprentissage

Le backend trie les journaux par date. À chaque date historique, il construit une ligne par équipement. Les variables sont calculées uniquement avec les événements antérieurs à cette date. La cible est ensuite calculée dans une fenêtre future indépendante :

```text
y = 1 si warning, critical ou failed survient dans l'heure suivante
y = 0 sinon
```

Les dates trop récentes sont exclues de l'entraînement, car leur heure future n'est pas encore entièrement observable. Cela empêche de créer de faux labels négatifs.

### 18.2 Variables utilisées

Le vecteur contient onze variables : incidents liés sur sept jours, succès liés sur sept jours, incidents globaux sur 24 heures, heures depuis la dernière activité, cinq indicateurs de type d'équipement, puis sinus et cosinus de l'heure. Le nom ou l'adresse IP servent uniquement à rattacher un journal au bon équipement.

### 18.3 Entraînement Random Forest

Une Random Forest entraîne 300 arbres de décision sur des sous-échantillons différents. Chaque arbre apprend des séparations différentes. La probabilité finale est la moyenne des votes des arbres. `class_weight="balanced_subsample"` réduit l'effet du déséquilibre entre les anomalies rares et les situations normales.

Il n'existe aucune addition manuelle de points dans cette étape. La valeur affichée vient directement de :

```python
probability = model.predict_proba(features)[0, 1]
```

### 18.4 Validation chronologique

Les 80 % d'observations les plus anciennes entraînent un modèle de validation et les 20 % les plus récentes servent de test. La métrique affichée est la `balanced accuracy`, moyenne du taux de détection des anomalies et du taux de reconnaissance des cas normaux. Elle est mieux adaptée qu'une accuracy simple lorsque les anomalies sont minoritaires.

Avec la base actuelle, le pipeline obtient 117 exemples, dont 26 positifs et 91 négatifs, et 75 % de balanced accuracy. Ce chiffre décrit uniquement ce petit jeu local ; il ne garantit pas 75 % sur un autre réseau.

### 18.5 Interprétation

Une prévision de 92 % signifie que 92 % des arbres ont voté pour la classe « anomalie dans l'heure suivante » compte tenu des variables actuelles. Il s'agit d'une probabilité produite par le modèle, pas d'une certitude. Plus d'historique, de télémétrie et de pannes variées seront nécessaires pour la calibrer et la généraliser.

Elle est limitée à 95 %, car une prévision ne doit jamais être présentée comme absolument certaine.

---

## 19. Pourquoi anomalies et prédictions sont séparées

| Élément | Anomalies | Prédictions |
|---|---|---|
| Question | Que se passe-t-il maintenant ? | Que risque-t-il de se passer ? |
| Source principale | Événements et statuts enregistrés | Risque, incidents récents et ancienneté |
| Temps | Présent et passé | Futur |
| Résultat | Critique, warning ou failed | 24 h, 72 h ou 7 jours |
| Action | Diagnostic et correction | Maintenance préventive |

Un équipement peut avoir une anomalie sans forte prédiction future si le problème a été corrigé rapidement. Inversement, plusieurs avertissements faibles peuvent produire une prévision de dégradation même si aucun incident critique n'est actif.

---

## 20. Sécurité et choix responsables

### 20.1 Aucune correction automatique d'anomalie

Les recommandations restent en lecture seule. Une commande correcte sur un routeur peut être incorrecte sur un autre modèle. L'administrateur doit donc valider la cible et la syntaxe.

### 20.2 Telnet limité au laboratoire

Telnet transmet les données sans chiffrement. Il est utilisé parce que GNS3 expose naturellement des consoles Telnet locales. Il ne faut pas l'exposer à Internet ni l'utiliser tel quel en production.

### 20.3 Identifiants

Les champs historiques `ssh_user` et `ssh_password` existent encore. Dans un produit réel, les mots de passe ne devraient pas être stockés en clair dans SQLite. Il faudrait utiliser un coffre de secrets, par exemple HashiCorp Vault, Azure Key Vault ou un gestionnaire équivalent.

### 20.4 Validation des scans

La limite de 4096 adresses évite qu'une erreur de saisie lance un scan extrêmement large. Un scan ne doit être réalisé que sur un réseau autorisé.

---

## 21. Tests et validation

Les validations effectuées pendant le développement comprennent :

- compilation Python avec `compileall` ;
- import et démarrage de FastAPI ;
- test des endpoints avec des requêtes HTTP ;
- ESLint pour le frontend ;
- compilation TypeScript ;
- build de production Vite ;
- scan réel de `127.0.0.1` ;
- synchronisation réelle du projet GNS3 `NetAutoLm` ;
- commande Telnet réelle `show ip` sur PC1 ;
- génération et rendu visuel du rapport PDF.

Exemple Telnet validé :

```text
PC1> show ip
IP/MASK : 192.168.10.10/24
GATEWAY : 192.168.10.1
```

---

## 22. Limites actuelles à annoncer honnêtement

Une bonne soutenance ne cache pas les limites. Elle montre que les choix sont compris.

1. Les IP de certains nœuds GNS3 ne sont pas automatiquement connues.
2. Le scanner natif est moins précis que Nmap.
3. La télémétrie CPU/mémoire concerne le backend, pas chaque routeur.
4. L'historique du trafic n'est pas encore persisté.
5. Isolation Forest utilise peu de variables et peu d'équipements.
6. Le modèle supervisé est entraîné sur un historique local encore court ; sa généralisation doit être confirmée avec davantage de données.
7. Telnet n'est adapté qu'à un laboratoire local.
8. SQLite convient au prototype, mais pas à une forte concurrence.
9. Les recommandations sont génériques et doivent être validées par un administrateur.

Ces limites donnent directement les axes d'amélioration du projet.

---

## 23. Évolutions proposées

### Court terme

- installer Nmap et exploiter ses informations de ports, OS et MAC ;
- ajouter SNMP pour mesurer chaque équipement ;
- enregistrer CPU, mémoire, latence et erreurs d'interfaces ;
- sauvegarder l'historique du trafic dans SQLite ou PostgreSQL ;
- ajouter des tests automatisés des endpoints.

### Moyen terme

- remplacer SQLite par PostgreSQL ;
- ajouter authentification, rôles et chiffrement des secrets ;
- utiliser WebSocket pour certaines télémétries ;
- versionner les templates de configuration ;
- ajouter sauvegarde et restauration des configurations.

### Long terme ML

- collecter plusieurs mois de données ;
- étiqueter les pannes réelles ;
- entraîner un classifieur supervisé ;
- comparer Random Forest, XGBoost et LightGBM ;
- expliquer les prédictions avec SHAP ;
- surveiller la dérive du modèle ;
- déployer un registre de modèles avec MLflow.

---

## 24. Déroulement conseillé de la soutenance

### Démonstration de 10 minutes

1. **Introduction - 1 minute** : problème, objectif et architecture.
2. **Dashboard - 1 minute** : indicateurs, topologie et trafic.
3. **Inventaire - 1 minute** : synchronisation GNS3.
4. **Supervision - 2 minutes** : scan d'une cible et progression.
5. **Telnet - 1 minute** : commande `show ip` en lecture.
6. **Anomalies - 1 minute** : événement, diagnostic et recommandations.
7. **Prédictions - 1 minute** : horizon, confiance et différence avec anomalie.
8. **ML - 1 minute** : Isolation Forest non supervisé et limites.
9. **PDF et conclusion - 1 minute** : génération du rapport et perspectives.

### Conseils

- ouvrir GNS3 avant la démonstration ;
- vérifier que le projet `NetAutoLm` est ouvert ;
- démarrer les nœuds nécessaires ;
- démarrer FastAPI avant Vite ;
- préparer une commande de lecture sans risque ;
- ne pas lancer un scan trop large pendant la soutenance ;
- garder un PDF déjà généré en cas de problème réseau.

---

## 25. Questions probables du jury et réponses

### « Est-ce vraiment de l'intelligence artificielle ? »

Oui. Isolation Forest assure la détection non supervisée des états atypiques actuels. Une Random Forest supervisée apprend séparément à prédire si une anomalie apparaîtra pendant l'heure suivante.

### « Pourquoi utiliser un modèle supervisé ? »

Parce que la question possède une cible précise : anomalie ou absence d'anomalie dans une fenêtre future. Les journaux datés permettent de créer cette étiquette sans saisie manuelle. Le backend refuse toutefois l'entraînement si les deux classes ne sont pas suffisamment représentées.

### « Pourquoi Isolation Forest ? »

Il fonctionne sans labels, convient à la détection de valeurs atypiques et reste relativement simple à expliquer. Il est adapté à une première étape lorsque les pannes historiques sont rares.

### « Quelle est la précision du modèle ? »

La validation chronologique locale donne actuellement 75 % de balanced accuracy sur 117 fenêtres. Ce résultat est une mesure de prototype, pas une garantie de production, car l'historique est encore court.

### « Le score de 80 % signifie-t-il 80 % de probabilité de panne ? »

Sur la page Anomalies, le `risk_score` reste un indice d'anormalité. Sur la page Prédictions, 80 % est la probabilité retournée par `RandomForestClassifier.predict_proba`. Elle reste à interpréter avec prudence tant que la calibration n'a pas été évaluée sur un historique plus grand.

### « Utilisez-vous encore une formule heuristique ? »

Non. La formule de points a été supprimée. Le score affiché vient exclusivement du vote probabiliste des arbres entraînés. Les seuils 40 % et 70 % servent seulement à colorer et prioriser l'interface ; ils ne calculent pas la probabilité.

### « Comment éviter les faux positifs ? »

Il faut enrichir les variables, collecter davantage d'historique, calibrer les seuils, comparer les résultats avec les incidents réels et permettre à l'administrateur de confirmer ou rejeter une alerte.

### « Pourquoi Telnet et pas SSH ? »

GNS3 expose les consoles locales par Telnet. Cela simplifie la démonstration dans un laboratoire isolé. Pour la production, SSH chiffré et un coffre de secrets sont obligatoires.

### « Que se passe-t-il si GNS3 est indisponible ? »

L'API retourne une erreur explicite. Les données déjà présentes dans SQLite restent consultables, mais la topologie et la synchronisation ne peuvent pas être actualisées.

### « Pourquoi React et FastAPI ? »

React permet une interface dynamique avec graphiques, filtres et mises à jour sans rechargement. FastAPI s'intègre naturellement aux bibliothèques réseau et ML Python tout en fournissant une API rapide et validée.

### « Comment passer en production ? »

Il faudrait ajouter PostgreSQL, authentification, HTTPS, gestion des rôles, coffre de secrets, tâches asynchrones persistantes, supervision du backend, tests, sauvegardes et déploiement conteneurisé.

---

## 26. Conclusion à présenter

Vous pouvez conclure ainsi :

> NetAutoML réunit supervision, automatisation réseau et aide à la décision. Le projet communique réellement avec GNS3, découvre les équipements, exécute des commandes Telnet, suit les incidents et génère des rapports. Isolation Forest repère les comportements atypiques actuels sans labels. Une Random Forest supervisée apprend ensuite sur les journaux temporels afin d'estimer la probabilité d'une anomalie pendant l'heure suivante. Aucun score heuristique n'est utilisé pour cette prédiction. La prochaine étape est d'enrichir l'historique et la télémétrie afin d'améliorer la généralisation et la calibration du modèle.
