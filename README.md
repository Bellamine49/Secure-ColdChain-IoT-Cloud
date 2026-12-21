![ColdChain — Monitoring refrigerated transport and storage](docs/images/banner.svg)

[Français](README.fr.md) · [Deployment guide (FR)](docs/deploiement.md) · [Grafana dashboard](grafana/ColdChain-Grafana-V4.json)

# ColdChain | Secure multi-site IoT monitoring

**What happens to a temperature spike when a refrigerated truck loses coverage?** ColdChain keeps collecting readings locally. When connectivity returns, the publisher forwards pending events with their original timestamps so operators can review what happened during the outage.

Built by **Mohammed Bellamine** and **Mariam Lagrou** at ENSA Kénitra under the supervision of Prof. Kissi.

## Video demo

[![Watch the demo](docs/images/demo.jpg)](https://raw.githubusercontent.com/Bellamine49/Secure-ColdChain-IoT-Cloud/main/docs/video/coldchain.mp4)

[**Watch the demo · 53 s · MP4**](https://raw.githubusercontent.com/Bellamine49/Secure-ColdChain-IoT-Cloud/main/docs/video/coldchain.mp4) — EVE-NG topology, IPsec tunnels, live Grafana readings and recovery after a network outage.

## Dashboard

![Grafana showing temperature, door and motion readings for four simulated sensors](docs/images/grafana.webp)

S1 and S2 monitor the warehouse. S3 and S4 monitor the truck. The dashboard also tracks humidity. A motion event with the door closed warrants investigation. The lab uses a temperature range of 2–8 °C.

## Run the offline demo

With Python 3.10+ and no cloud credentials, run these commands from the repository root.

```bash
python lab/reprise.py --test
python run_tests.py
```

Use `python3` where required. The first command simulates an outage. The second runs the full offline suite.

| Test | Observed locally |
| --- | --- |
| 60-second outage | 48 readings queued, all 144 recovered after reopening SQLite, timestamps preserved |
| Duplicate input | 24 input records yielded 12 distinct events |
| Invalid data and write errors | Malformed readings rejected, simulated transient failure retried |
| Temperature excursion | S4 reached 11.5 °C in the lab scenario |

These tests use mock transports. They exercise recovery logic without starting Docker, Cooja, Pub/Sub or InfluxDB.

## How a reading reaches the cloud

```mermaid
flowchart TD
  A["Warehouse · S1 and S2"] --> B["Warehouse gateway"]
  C["Truck · S3 and S4"] --> D["Truck gateway"]
  B --> E["Mosquitto · MQTT over TLS"]
  D --> E
  E --> F["Node-RED · HMAC checks and deduplication"]
  F --> G["Local measurement log"]
  G --> H["Python publisher · SQLite queue"]
  H --> I["Google Cloud Pub/Sub"]
  I --> J["Python subscriber · Compute Engine"]
  J --> K["InfluxDB"]
  K --> L["Grafana · Dashboards and alerts"]
```

The publisher tracks its read position in the local log. It marks an event as sent after Pub/Sub confirms publication. The subscriber checks event IDs and writes to InfluxDB. To validate a real outage, compare the IDs recorded locally with the IDs stored in the cloud for the same time window.

Grafana sits behind an HTTPS load balancer. Cloud Armor filters web requests and Identity-Aware Proxy checks user access.

## Network lab

![EVE-NG topology with headquarters, truck, warehouse and simulated WAN](docs/images/eve-ng.webp)

The EVE-NG lab connects headquarters to the warehouse and truck through two pfSense IPsec tunnels. The headquarters IoT server was used for early simulations. In the integrated demonstration, the publisher on the Cooja host connects directly to Pub/Sub. The simulated WAN is a separate network experiment.

## Repository guide

| Directory | Contents |
| --- | --- |
| [cloud](cloud/) | Publisher, subscriber, persistence and message validation |
| [edge](edge/) | Available IoT gateway, Node-RED, Mosquitto and Compose reference files |
| [grafana](grafana/) | Dashboard V4 and a sample thermal alert for the EVE-NG simulator |
| [lab](lab/) | Temperature, motion and connectivity simulations |
| [docs](docs/deploiement.md) | Network plan, configuration and recovery checks |

**Reproducibility.** The Python demo runs independently. The [edge reference](edge/README.md) is incomplete. The final Cooja scenario, ML detector and quarantine flows are not included. The cloud deployment requires separately provisioned resources and credentials.

## Contributors

- **Mariam Lagrou** — Cooja, IoT gateways, MQTT, Node-RED and local monitoring.
- **Mohammed Bellamine** — EVE-NG, pfSense, IPsec, Google Cloud integration and cloud monitoring.
- **Joint work** — sensor integration, test scenarios and the outage demonstration.
