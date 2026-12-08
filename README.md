# CSW Scope Builder

> **Disclaimer: use at your own risk.** See [Disclaimer](#disclaimer) below.

Interactive CLI for Cisco Secure Workload (CSW / Tetration) that builds child
scopes from inventory tags. It walks you from tenant selection through scope
browsing and tag selection to a draft preview, and only pushes changes to CSW
after you confirm.

## Workflow

1. **Define the tenant**: enter the CSW URL and the API credentials file.
2. **Browse scopes**: start at the top-level scopes and drill down as needed.
3. **Select the parent scope**: the scope that will receive the new children.
4. **Review available tags**: every `user_*` inventory tag in that scope, with
   item coverage, unique value count and example values.
5. **Pick one or more tags**: multiple tags are combined with AND.
6. **Review the draft**: the parent scope with each proposed child and the
   match rule it would use. Existing scopes are marked and skipped.
7. **Confirm and push**: creates the new scopes in CSW.
8. **Optionally commit**: commits the pending scope changes under the root scope.

## Requirements

- Python 3.9+
- A CSW API key with permission to read inventory and manage scopes
  (`app_policy_management` and `user_data_upload`/`sensor_management` style
  capabilities as required by your tenant)

```bash
pip install -r requirements.txt
```

## Credentials

Create `api_credentials.json` in the same directory (or point the script at
another path when prompted):

```json
{
  "api_key": "YOUR_API_KEY",
  "api_secret": "YOUR_API_SECRET"
}
```

`api_credentials.json` is excluded by `.gitignore`. Never commit it.

## Usage

```bash
python3 scope-builder.py
```

Example session:

```
CSW URL [https://cyberblue.tetrationcloud.com]:
Credentials file [api_credentials.json]:

Number = drill down, 's' = select this scope, 'b' = back, 'q' = quit: s
Your selection: 1            # user_APP

CYBERBLUE:INSIDE:PROD
├── CTB  [NEW]
│       match: user_APP=CTB
└── DC  [EXISTS - will be skipped]
        match: user_APP=DC

Push these scopes to CSW? (yes/no):
```

## Behavior notes

- **Child scope name**: the tag value(s) joined with `-`. With several tags, one
  child is created per combination of values that exists in inventory.
- **Missing tags**: inventory items missing any selected tag are ignored.
- **Name collisions**: CSW scope names are case-insensitive. Existing names are
  matched case-insensitively and skipped, so `ctb` and `CTB` are treated as the
  same scope.
- **Scope query**: each child uses `user_<TAG> == <value>` (AND-ed for multiple
  tags).
- **Commit**: new scopes stay pending until committed. The commit applies to
  the whole root scope, so it also commits any other pending changes made by
  other users. Answer `no` at the prompt to commit later from the CSW UI.
- **TLS**: certificate verification is disabled in the client
  (`verify=False`). Change this in `connect()` if your tenant uses a trusted
  certificate.
- **Exclusions**: before the draft, you can exclude children whose names
  contain given substrings.

## Disclaimer

This is an independent, community project. It is **not** affiliated with,
endorsed by, or supported by Cisco Systems, Inc. "Cisco", "Secure Workload"
and "Tetration" are trademarks of their respective owners.

THIS SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND. USE IT AT YOUR
OWN RISK.

- This tool **creates and commits scopes in a live CSW tenant**. Scope changes
  can affect policy enforcement, workload visibility and segmentation. Misuse or
  bugs could cause outages or security gaps.
- **Test in a lab or non-production tenant first**, and review the draft output
  carefully before confirming a push or commit.
- The commit step applies to the entire root scope, including pending changes
  made by other users.
- You are solely responsible for protecting your API credentials. Never commit
  `api_credentials.json` or share your API key and secret.
- The authors and contributors accept no liability for any damages, data loss,
  downtime or other consequences arising from the use of this software.

## License

Released under the [MIT License](LICENSE).

## Tips

- Good tags have a moderate number of values and are present on most inventory
  items. Single-value tags (for example an environment tag) add a level that
  splits nothing.
- Avoid high-cardinality tags such as hostnames and `user_orchestrator_system/*`
  metadata.
- Try a small parent scope first.
