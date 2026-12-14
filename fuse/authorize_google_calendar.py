import argparse

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def authorize(credentials_path: str, token_path: str) -> None:
    flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
    creds = flow.run_local_server(port=8080)
    with open(token_path, "w", encoding="utf-8") as token_file:
        token_file.write(creds.to_json())
    print(f"Google token saved to {token_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Authorize Fuse for Google Calendar")
    parser.add_argument("--credentials", required=True)
    parser.add_argument("--token", default="google_token.json")
    args = parser.parse_args()
    authorize(args.credentials, args.token)
