# Grafana dashboard

Live dashboard in Grafana Cloud that reads ThingSpeak channel `3609682` (moisture = field1, light = field2).

## Recreate it in another Grafana

1. **Connections → Add new connection → Infinity** → *Add new data source*, name it `ThingSpeak`.
2. **Authentication → API Key Value pair**: Key `api_key`, Value = the channel's **Read API Key**, Add to **Query Param**.
   Allowed hosts: `https://api.thingspeak.com`. Save & test.
3. **Dashboards → New → Import** → upload `wn-lora-dashboard.json` → pick the `ThingSpeak` data source.

The key lives only in the data source settings, never in the dashboard JSON.
