# Phone access

[Back to the README](../README.md)

Install [Tailscale](https://tailscale.com/) on the PC and the phone, with the same account on both. Run `python app.py --remote` once: it writes `remote.json` and prints the phone link. Then restart the app.
The app then listens on the network, but it answers only Tailscale addresses (100.64.0.0/10) that bring the token. Delete `remote.json` to turn phone access off.
If `remote.json` has an [ntfy](https://ntfy.sh/) topic, the app sends an alert to the ntfy app on the phone when the CPU or GPU runs hot, and when a scheduled post goes up or fails.
