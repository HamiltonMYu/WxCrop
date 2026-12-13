# Google Earth Engine service-account config for the sat_age scripts.
# Copy to ee_env.sh (gitignored), fill in your values, then `source ee_env.sh` before running any _*.py.
export EE_SERVICE_ACCOUNT="<your-sa>@<gcp-project>.iam.gserviceaccount.com"
export EE_PROJECT="<gcp-project>"
export EE_KEY_PATH="$HOME/.config/ee-key.json"   # path to the private key JSON (never commit the key)
