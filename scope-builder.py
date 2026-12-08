from tetpyclient import RestClient
import requests
import json
import sys

requests.packages.urllib3.disable_warnings()

DEFAULT_ENDPOINT = "https://cyberblue.tetrationcloud.com"
DEFAULT_CREDENTIALS = "api_credentials.json"
LINE = "=" * 70


def header(title):
    print(f"\n{LINE}\n{title}\n{LINE}")


def connect():
    header("DEFINE TENANT")
    endpoint = input(f"CSW URL [{DEFAULT_ENDPOINT}]: ").strip() or DEFAULT_ENDPOINT
    if not endpoint.startswith("http"):
        endpoint = "https://" + endpoint
    creds = input(f"Credentials file [{DEFAULT_CREDENTIALS}]: ").strip() or DEFAULT_CREDENTIALS

    client = RestClient(endpoint.rstrip("/"), credentials_file=creds, verify=False)
    resp = client.get("/app_scopes")
    if resp.status_code == 401:
        sys.exit(f"\nAuthentication failed (401) for {endpoint} using {creds}.")
    if resp.status_code != 200:
        sys.exit(f"\nFailed to fetch scopes. Status: {resp.status_code} {resp.text[:200]}")
    print(f"\nConnected to {endpoint} ({len(resp.json())} scopes)")
    return client


def get_scopes(client):
    return client.get("/app_scopes").json()


def children_of(scopes, scope):
    return [s for s in scopes if s.get("parent_app_scope_id") == scope["id"]]


def top_level(scopes):
    ids = {s["id"] for s in scopes}
    return [s for s in scopes if s.get("parent_app_scope_id") not in ids]


def root_of(scopes, scope):
    by_id = {s["id"]: s for s in scopes}
    while scope.get("parent_app_scope_id") in by_id:
        scope = by_id[scope["parent_app_scope_id"]]
    return scope


def pick_scope(client):
    scopes = get_scopes(client)
    current, trail = None, []

    while True:
        options = top_level(scopes) if current is None else children_of(scopes, current)
        header("SCOPES" if current is None else f"SCOPE: {current['name']}")
        if current is None:
            print("Top-level scopes:")
        for i, s in enumerate(options, 1):
            n = len(children_of(scopes, s))
            print(f"{i}. {s['short_name']}  ({s['name']})" + (f"  [{n} child scope(s)]" if n else ""))
        if current is not None and not options:
            print("(no child scopes)")

        prompt = "\nNumber = drill down"
        if current is not None:
            prompt += ", 's' = select this scope, 'b' = back"
        prompt += ", 'q' = quit: "
        choice = input(prompt).strip().lower()

        if choice == "q":
            return None
        if choice == "b" and current is not None:
            current = trail.pop() if trail else None
        elif choice == "s" and current is not None:
            return current
        elif choice.isdigit() and 1 <= int(choice) <= len(options):
            if current is not None:
                trail.append(current)
            current = options[int(choice) - 1]
            if not children_of(scopes, current):
                if input(f"\n'{current['name']}' has no child scopes. Select it as the parent? (y/n): ").strip().lower() == "y":
                    return current
        else:
            print("Invalid choice.")


def fetch_inventory(client, scope_name, limit=1000):
    results, offset = [], None
    while True:
        payload = {"scopeName": scope_name, "limit": limit, "filter": {}}
        if offset:
            payload["offset"] = offset
        try:
            data = client.post("/inventory/search", json_body=json.dumps(payload)).json()
        except Exception as e:
            print(f"ERROR decoding inventory response: {e}")
            break
        results.extend(data.get("results", []))
        offset = data.get("offset")
        if not offset:
            break
    return results


def flatten(val):
    if isinstance(val, list):
        return None if not val else (val[0] if len(val) == 1 else ",".join(str(x) for x in val))
    return val


def discover_tags(inventory):
    tags = {}
    for item in inventory:
        for key, val in item.items():
            if not key.startswith("user_") or val in (None, "", []):
                continue
            vals = val if isinstance(val, list) else [val]
            d = tags.setdefault(key, {"count": 0, "values": set()})
            d["count"] += 1
            d["values"].update(str(v) for v in vals)
    return tags


def pick_tags(tags, total):
    header("AVAILABLE TAGS")
    fields = sorted(tags)
    for i, f in enumerate(fields, 1):
        vals = sorted(tags[f]["values"])
        more = f", ... (+{len(vals) - 5} more)" if len(vals) > 5 else ""
        print(f"{i}. {f}  [{tags[f]['count']}/{total} items, {len(vals)} unique values]")
        print(f"     e.g. {', '.join(vals[:5])}{more}")

    print("\nEnter tag number(s), comma-separated (multiple = combined with AND). 'q' to quit.")
    while True:
        choice = input("Your selection: ").strip()
        if choice.lower() == "q" or not choice:
            return None
        try:
            idx = [int(x) for x in choice.split(",")]
            if all(1 <= i <= len(fields) for i in idx):
                return [fields[i - 1] for i in idx]
        except ValueError:
            pass
        print("Invalid selection.")


def build_children(inventory, fields):
    combos = set()
    for item in inventory:
        values = [flatten(item.get(f)) for f in fields]
        if all(v not in (None, "") for v in values):
            combos.add(tuple(str(v) for v in values))
    return sorted(combos)


def make_query(fields, values):
    filters = [{"type": "eq", "field": f, "value": v} for f, v in zip(fields, values)]
    return filters[0] if len(filters) == 1 else {"type": "and", "filters": filters}


def print_draft(parent, fields, combos, existing):
    header("DRAFT")
    print(f"Parent : {parent['name']}")
    print(f"Tags   : {' AND '.join(fields)}\n")
    print(parent["name"])
    new = 0
    for i, values in enumerate(combos):
        last = i == len(combos) - 1
        name = "-".join(values)
        is_new = f"{parent['name']}:{name}".lower() not in existing
        new += is_new
        query = " AND ".join(f"{f}={v}" for f, v in zip(fields, values))
        print(f"{'└── ' if last else '├── '}{name}  [{'NEW' if is_new else 'EXISTS - will be skipped'}]")
        print(f"{'    ' if last else '│   '}    match: {query}")
    print(f"\nNew: {new}   Already existing: {len(combos) - new}")


def filter_combos(combos):
    raw = input("\nExclude names containing (comma-separated, blank for none): ").strip()
    if not raw:
        return combos
    excl = [x.strip().lower() for x in raw.split(",") if x.strip()]
    return [c for c in combos if not any(x in "-".join(c).lower() for x in excl)]


def push(client, scopes, parent, fields, combos):
    existing = {s["name"].lower() for s in scopes}
    created = failed = skipped = 0
    for values in combos:
        name = "-".join(values)
        if f"{parent['name']}:{name}".lower() in existing:
            skipped += 1
            continue
        body = {"short_name": name, "short_query": make_query(fields, values), "parent_app_scope_id": parent["id"]}
        data = client.post("/app_scopes", json_body=json.dumps(body)).json()
        if "name" in data:
            print(f"  created: {data['name']}")
            created += 1
        else:
            print(f"  FAILED : {name}: {data.get('error', data)}")
            failed += 1
    print(f"\nCreated: {created}   Skipped (existing): {skipped}   Failed: {failed}")
    return created


def commit(client, root):
    resp = client.post("/app_scopes/commit_dirty", json_body=json.dumps({"root_app_scope_id": root["id"], "sync": True}))
    if resp.status_code in (200, 202):
        print(f"Committed scope changes under root '{root['name']}'.")
    else:
        print(f"Commit failed. Status: {resp.status_code} {resp.text[:200]}")


def main():
    client = connect()
    while True:
        parent = pick_scope(client)
        if not parent:
            print("Exiting.")
            return
        print(f"\nSelected parent scope: {parent['name']}")

        print("Fetching inventory...")
        inventory = fetch_inventory(client, parent["name"])
        tags = discover_tags(inventory)
        if not tags:
            print(f"No user tags found on {len(inventory)} inventory item(s) in this scope.")
        else:
            fields = pick_tags(tags, len(inventory))
            combos = build_children(inventory, fields) if fields else []
            if fields and not combos:
                print("No items have values for all selected tags.")
            elif fields:
                combos = filter_combos(combos)
                scopes = get_scopes(client)
                print_draft(parent, fields, combos, {s["name"].lower() for s in scopes})
                if combos and input("\nPush these scopes to CSW? (yes/no): ").strip().lower() in ("y", "yes"):
                    if push(client, scopes, parent, fields, combos):
                        root = root_of(get_scopes(client), parent)
                        if input(f"\nCommit changes under root scope '{root['name']}' now? (yes/no): ").strip().lower() in ("y", "yes"):
                            commit(client, root)
                        else:
                            print("Not committed. Scopes remain pending until committed in CSW.")
                else:
                    print("Nothing was created.")

        if input("\nStart another? (y/n): ").strip().lower() != "y":
            print("Exiting.")
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
