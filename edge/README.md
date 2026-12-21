# Maquette IoT · Fichiers de référence

Cette copie part de l’agent HMAC et du flux Node-RED disponibles. Le fichier Compose décrit la topologie du laboratoire. Il ne lance pas à lui seul la pile finale.

## Écarts à connaître

- La configuration Mosquitto a été reconstituée à partir des paramètres du laboratoire. Seul le listener TLS 8883 a été conservé. Le flux Node-RED a été adapté pour utiliser ce listener. Le conteneur Cooja n’a plus le mode privilégié. Ces adaptations restent à valider sous Docker.
- Fournir localement une autorité de confiance, un certificat serveur valable pour mosquitto, sa clé privée, le fichier passwd compatible avec les utilisateurs de config/acl et les variables indiquées dans compose.reference.yml. Ne jamais les commiter.
- Dans Node-RED, installer les nœuds de tableau de bord ui_*, vérifier la disponibilité du module crypto dans le nœud de validation, puis configurer le compte MQTT nodered et la CA. Vérifier la liaison entre /data/measures.log et le fichier lu par le Publisher.
- L’agent fourni signe id, sensor, site, seq, temp et ts. Cette ancienne version ne couvre pas hum, motion, door ou via. Récupérer ensemble les versions finales de l’agent et du validateur avant utilisation réelle.
- Il manque les sources des motes et coldchain.csc, les fichiers définitifs de secmon et mldetect, les règles de quarantaine finales et la configuration Telegraf. Ne pas lancer tous les services du modèle en l’état.

Pour essayer la reprise indépendamment de ce laboratoire, exécuter depuis la racine `python run_tests.py`.
