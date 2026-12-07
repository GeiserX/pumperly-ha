<p align="center">
  <img src="https://raw.githubusercontent.com/GeiserX/pumperly-ha/main/docs/images/banner.svg" alt="Pumperly Fuel Prices for Home Assistant" width="900"/>
</p>

# Pumperly Fuel Prices for Home Assistant

[![HACS Validation](https://github.com/GeiserX/pumperly-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/GeiserX/pumperly-ha/actions/workflows/validate.yml)
[![Tests](https://github.com/GeiserX/pumperly-ha/actions/workflows/tests.yml/badge.svg)](https://github.com/GeiserX/pumperly-ha/actions/workflows/tests.yml)
[![License](https://img.shields.io/github/license/GeiserX/pumperly-ha?style=flat-square)](https://github.com/GeiserX/pumperly-ha/blob/main/LICENSE)
[![codecov](https://codecov.io/gh/GeiserX/pumperly-ha/graph/badge.svg)](https://codecov.io/gh/GeiserX/pumperly-ha)
[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

A Home Assistant custom integration that tracks **fuel and EV charging prices** from a [Pumperly](https://github.com/GeiserX/Pumperly) instance: 16 fuel types, every country the instance covers, in your dashboard.

## Features

- Track cheapest, nearest, and average prices for any fuel type
- Support for gasoline, diesel, LPG, CNG, LNG, hydrogen, EV charging, and AdBlue
- Configurable search radius (1-50 km)
- Multi-step config flow with location picker
- Works with the public instance (pumperly.com) or self-hosted
- Diagnostic sensors for instance-wide statistics
- Polls every 30 minutes

## Quick start

1. In HACS, open **Custom repositories** and add `https://github.com/GeiserX/pumperly-ha` with category **Integration**.
2. Install **Pumperly Fuel Prices** and restart Home Assistant.
3. Go to **Settings** > **Devices & Services** > **Add Integration** and search for **Pumperly**.

Needs Home Assistant 2024.1 or later. Manual install, prerequisites and the setup steps are in [Getting started](https://github.com/GeiserX/pumperly-ha/blob/main/docs/getting-started.md).

## Documentation

- [Getting started](https://github.com/GeiserX/pumperly-ha/blob/main/docs/getting-started.md): HACS and manual install, prerequisites, the config flow
- [Usage](https://github.com/GeiserX/pumperly-ha/blob/main/docs/usage.md): sensors, attributes, fuel codes, refresh interval, a price-drop automation and a dashboard card
- [Related projects](https://github.com/GeiserX/pumperly-ha/blob/main/docs/related.md)

Related: [Pumperly](https://github.com/GeiserX/Pumperly), the open-source fuel and EV route planner, and its public instance [pumperly.com](https://pumperly.com).

## Support this project

**Disclosure.** The hosting and hardware links below are affiliate or referral links: if you sign up or buy through them, the maintainer earns a commission at no extra cost to you.

- Seeed's current referral promotions at [Seeed Studio](https://www.seeedstudio.com/?ref=z9chjIn) (code `z9chjIn`; they vary and are not always on): Home Assistant Green to run Home Assistant and this integration.
- 20% off your first plan at [Hostinger VPS](https://www.hostinger.com/vps-hosting?REFERRALCODE=ZETQINFOOMAB) (code `ZETQINFOOMAB`): a Linux VPS, ready for Docker, to self-host your own [Pumperly](https://github.com/GeiserX/Pumperly) instance.
- $20 of starter credit at [Railway](https://railway.com?referralCode=QfZlHJ): running a Pumperly instance as a managed service, no server to look after.

Every GeiserX discount and way to help is on [geiserx.github.io/referrals](https://geiserx.github.io/referrals/).

[CashPilot](https://github.com/GeiserX/CashPilot) is a self-hosted dashboard that runs passive-income apps on hardware you already have. What it earns depends on your country, ISP and hardware. Its sign-up links are referral links that also support these projects.

A star on GitHub helps other people find the project. You can also back the work on [GitHub Sponsors](https://github.com/sponsors/geiserx), [Patreon](https://www.patreon.com/geiser) or [Buy Me a Coffee](https://www.buymeacoffee.com/geiser).

## License

[GPL-3.0-or-later](https://github.com/GeiserX/pumperly-ha/blob/main/LICENSE)
