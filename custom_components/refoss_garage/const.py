"""Constants for the Refoss Garage integration."""

DOMAIN = "refoss_garage"

CONF_REGION = "region"
CONF_KEY = "key"
CONF_USER_ID = "user_id"
CONF_UUID = "uuid"
CONF_MAC = "mac"
CONF_DEVICE_TYPE = "device_type"

# Refoss cloud sign-in endpoints. "auto" uses the global endpoint, which
# answers with a redirect (apiStatus 1030) to the account's home region.
REGIONS = {
    "auto": "https://iotx.refoss.net",
    "us": "https://iotx-us.refoss.net",
    "eu": "https://iotx-eu.refoss.net",
    "ap": "https://iotx-ap.refoss.net",
}

# Values the Refoss mobile app uses when talking to its cloud.
API_SECRET = "23x17ahWarFH6w29"
APP_VERSION = "1.17.0"
APP_TYPE = "refossProductionGoogleplay"
VENDOR = "refoss"

# Device types that expose Appliance.GarageDoor.State.
GARAGE_TYPES = ("msg100", "msg200")

# Seconds between local state polls.
SCAN_INTERVAL = 10
# Seconds a door is reported as opening/closing after a command,
# unless the device reports the new state sooner.
TRAVEL_TIME = 30
