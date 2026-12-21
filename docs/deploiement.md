# Déploiement et validation

## Réseau de laboratoire

| Site | LAN | Adresse WAN du pare-feu |
|---|---|---|
| Siège | 192.168.1.0/24 | 10.255.0.1 |
| Entrepôt | 10.30.10.0/24 | 10.255.0.2 |
| Camion | 10.20.10.0/24 | 10.255.0.3 |

Les pare-feu pfSense partagent le WAN simulé 10.255.0.0/29. Au siège, ADMIN-LINUX sert à l’administration, IOT-SERVER aux simulations. Contrôler les associations IKEv2 et IPsec, puis les compteurs de paquets dans les deux sens. La configuration LAN initiale était permissive. Les images des équipements et les sauvegardes privées ne sont pas distribuées.

## Intégration sur une infrastructure existante

Le déploiement réel exige des ressources Google Cloud et peut entraîner des frais. Utiliser un projet de test et des identités séparées. Les commandes suivantes utilisent Bash.

1. Dans le projet choisi, créer le topic coldchain-telemetry et l’abonnement pull coldchain-telemetry-sub avant les premiers envois. Attribuer au Publisher le rôle Pub/Sub Publisher sur le topic et à l’identité de la VM le rôle Pub/Sub Subscriber sur l’abonnement. Configurer les identifiants applicatifs Google (ADC) sur le poste du Publisher. Ne pas déposer de clé dans le projet.
2. Sur la VM Ubuntu, préparer InfluxDB 2 sur localhost:8086, organisation coldchain et bucket telemetry. Placer le jeton d’écriture dans cloud/.influx_token, accessible au seul utilisateur du service. Depuis la racine :

```bash
export GOOGLE_CLOUD_PROJECT="votre-id-projet"
chmod 600 cloud/.influx_token
python3 -m venv .venv
.venv/bin/python -m pip install -r cloud/requirements-vm.txt
.venv/bin/python -u cloud/subscriber_v3.py
```

3. Sur la machine de collecte, vérifier que le fichier ADC standard est lisible par le processus du conteneur (UID 1000). Avec une source Node-RED déjà fonctionnelle, indiquer le chemin absolu du journal existant :

```bash
export GOOGLE_CLOUD_PROJECT="votre-id-projet"
export MEASURES_FILE="/chemin/absolu/nodered/measures.log"
tail -1 "$MEASURES_FILE" | python3 cloud/publisher.py --check
docker compose -f compose.cloud.yml up -d --build
docker compose -f compose.cloud.yml logs -f cloud-publisher
```

Au premier lancement, le curseur commence à la fin du journal. Générer de nouvelles mesures après démarrage. Ne pas tronquer le fichier, remplacer son montage ou supprimer le volume publisher-state pendant une interruption. Le Publisher attend des lignes JSON complètes déjà validées par Node-RED. Une ligne invalide peut bloquer la lecture. Exemple synthétique après validation :

```json
{"id":"S4-301-example","sensor":"S4","site":"truck","seq":301,"temp":5.5,"hum":68,"door":0,"motion":1,"ts":"2026-12-17T18:00:00Z","via":"edge-truck"}
```

4. Dans Grafana, créer une source InfluxDB Flux pour coldchain/telemetry avec un jeton de lecture séparé. Remplacer fg71fagqdfrwgb dans les deux fichiers par son UID avant import. Importer le JSON dans Dashboards. Le YAML est un exemple de provisioning réservé à la source eve-ng-simulator. Configurer séparément les alertes Cooja, le SMTP et les contacts. Pour reproduire la supervision, surveiller la température au-dessus de 8 °C et la combinaison porte fermée et mouvement sur un même capteur du camion au même instant.
5. Pour l’accès externe, utiliser un backend Grafana derrière le répartiteur HTTPS, un certificat pour votre domaine, une politique Cloud Armor et un accès IAP réservé aux identités autorisées. Vérifier le refus d’un compte non autorisé. Les ressources Cloud ne sont pas provisionnées automatiquement.

## Essai de coupure

Laisser le poste de supervision connecté et couper uniquement l’accès Internet de la machine de collecte pendant une minute. Relever les identifiants locaux dans measures.log. Pendant une publication bloquée, le journal peut continuer à croître avant le transfert vers SQLite. À la reconnexion, comparer les identifiants locaux au champ event_id de la mesure temperature dans InfluxDB sur la même période UTC. Contrôler également les horodatages. Une courbe continue seule ne prouve pas que toutes les mesures sont présentes.

Le Publisher conserve les identifiants envoyés pendant sept jours. Le Subscriber enregistre les rejets localement et déduplique les écritures réussies pendant sept jours. Des points portant la même série et le même horodatage peuvent se recouvrir dans InfluxDB. Respecter une granularité suffisante pour les essais accélérés.
