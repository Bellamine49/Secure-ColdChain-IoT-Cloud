[English](README.md) · [Capture Grafana](docs/images/grafana.webp) · [Topologie EVE-NG](docs/images/eve-ng.webp)

# ColdChain | Supervision de la chaîne du froid

**Mohammed Bellamine & Mariam Lagrou** · ENSA Kénitra · Encadrement de Mme Kissi

Que devient une alerte de température quand un camion frigorifique traverse une zone sans réseau ? ColdChain conserve les mesures localement et reprend leur transmission en gardant l’heure de collecte. L’opérateur peut ainsi retrouver une excursion thermique sur la courbe après la reconnexion.

**4 capteurs simulés** · **2 sites surveillés** · **3 réseaux dans la maquette IPsec**

## Démonstration vidéo

[![Voir la démonstration](docs/images/demo.jpg)](https://raw.githubusercontent.com/Bellamine49/Secure-ColdChain-IoT-Cloud/main/docs/video/coldchain.mp4)

[**Voir la démonstration · 53 s · MP4**](https://raw.githubusercontent.com/Bellamine49/Secure-ColdChain-IoT-Cloud/main/docs/video/coldchain.mp4) — Topologie EVE-NG, tunnels IPsec, mesures dans Grafana et reprise après une coupure réseau.

## Essai en une commande

Depuis la racine du dépôt, avec Python 3.10 ou plus récent, sans compte Cloud ni bibliothèque supplémentaire :

```bash
python run_tests.py
```

Sous macOS ou Linux, utiliser `python3` si nécessaire. Pour rejouer seulement la coupure, lancer `python lab/reprise.py --test`.

| Scénario hors ligne | Vérification |
|---|---|
| Coupure simulée de 60 secondes | 48 mesures en attente sur 144, réouverture de SQLite, 144 restituées et file vide |
| Publisher et Subscriber | 12 identifiants distincts après relecture de 24 lignes, horodatage et mouvement conservés |
| Erreurs | Rejet de données invalides, nouvelle tentative après erreur d’écriture simulée |
| Température | Simulation de trois minutes avec un pic sur S4 |

Ces tests utilisent des transports simulés. Ils ne sollicitent ni Cooja, ni Google Cloud, ni une base InfluxDB réelle.

## Parcours d’une mesure

```mermaid
flowchart TD
  A["Cooja · S1 et S2 · Entrepôt"] --> B["Passerelle entrepôt"]
  C["Cooja · S3 et S4 · Camion"] --> D["Passerelle camion"]
  B --> E["Mosquitto · MQTT sur TLS"]
  D --> E
  E --> F["Node-RED · Validation et déduplication"]
  F --> G["Journal local · measures.log"]
  G --> H["Publisher Python · File SQLite"]
  H --> I["Google Cloud Pub/Sub"]
  I --> J["Subscriber Python sur Compute Engine"]
  J --> K["InfluxDB · Historique"]
  K --> L["Grafana · Visualisation et alertes"]
```

S1 et S2 suivent l’entrepôt. S3 et S4 suivent le camion. Le tableau de bord affiche la température, l’humidité, les portes et les mouvements. Un mouvement avec porte fermée justifie une vérification. Il ne suffit pas à établir une intrusion.

## Explorer le projet

| Dossier | Contenu |
|---|---|
| [cloud](cloud/) | Publication, file persistante, réception, déduplication et écriture InfluxDB |
| [grafana](grafana/) | Dashboard V4 au format JSON et exemple d’alerte thermique pour le simulateur |
| [lab](lab/) | Scripts de simulation utilisés avant l’intégration avec Cooja |
| [edge](edge/) | Partie IoT disponible, agent, flux Node-RED, Mosquitto et référence Compose |
| [Guide technique](docs/deploiement.md) | Configuration du Cloud, architecture réseau et protocole de reprise |

## Deux environnements complémentaires

Dans EVE-NG, deux tunnels IPsec relient le siège au camion et à l’entrepôt. Le serveur IoT du siège a servi aux premiers essais. Dans la démonstration intégrée, le Publisher de la machine Cooja rejoint directement Pub/Sub. Ce trajet ne traverse pas les tunnels du laboratoire.

L’accès web à Grafana passe par un répartiteur HTTPS, Cloud Armor et Identity-Aware Proxy. Les règles WAF ciblent notamment SQLi et XSS. IAP vérifie les droits de l’utilisateur.

## Contributions et périmètre

- **Mariam Lagrou** — simulation Cooja, passerelles IoT, MQTT, traitements Node-RED et supervision locale.
- **Mohammed Bellamine** — réseau EVE-NG, pfSense, IPsec, intégration Pub/Sub, serveur de supervision et accès Cloud.
- **En binôme** — raccordement des mesures, scénarios de test et démonstration.

La démonstration Python est autonome. Le dossier Edge contient une version partielle de la maquette. Les scénarios Cooja et le détecteur ML final restent à intégrer. Voir [les limites de cette version](edge/README.md).
