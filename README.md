# Refoss Garage

A Home Assistant integration for **Refoss garage door openers** (MSG100 / MSG200; Refoss is Meross's sister brand) that runs **locally**.

You sign in once with your Refoss app account. The integration fetches the account's device key and lists your openers, then signs out without storing your password. From then on, Home Assistant controls the opener directly on your network. No cloud round-trips, and the Refoss app keeps working.

## Features

- Garage door entity (`cover`, device class `garage`) with open, close and live open/closed state (polled every 10 s)
- Region selection (Automatic, US, Europe, Asia-Pacific). Automatic follows Refoss's redirect to your account's home region
- Supports Refoss accounts that require a verification code
- Finds the opener's IP address automatically and follows it if DHCP gives it a new one

## Installation

### HACS

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/jbeuckm/refoss_garage`, category **Integration**.
2. Install **Refoss Garage** and restart Home Assistant.

### Manual

Copy `custom_components/refoss_garage` into your Home Assistant `config/custom_components/` folder and restart.

## Setup

Settings → Devices & Services → **Add Integration** → **Refoss Garage**. Then:

1. Choose your region (Automatic works for most accounts) and enter your Refoss app email and password.
2. Pick the opener, if you have more than one.
3. Confirm its local IP address. It's pre-filled when Home Assistant can see the device on the network.

## How it works

Refoss/Meross devices accept HTTP commands at `http://<device>/config`, signed with a key belonging to the cloud account the device is paired to. This integration gets that key from the Refoss cloud sign-in API and uses it to sign local `Appliance.GarageDoor.State` requests.

## Notes

- Only the account key, user id and device details are stored, not your password. If you change your Refoss password, the key normally stays the same.
- Requires Home Assistant to reach the opener on your LAN (TCP port 80).
- Not affiliated with Refoss or Meross.
