# ContextRoute on Databricks Free Edition

The operator command loads the existing app's synthetic passages and bundled MiniLM vectors into a temporary Delta table. It creates one standard Databricks AI Search endpoint and a triggered Delta Sync index, waits for the index to report all rows ready, and queries it through the official Databricks API. Every returned passage ID, file, source type and quotation must match the same revision in the app before the command publishes a receipt.

The web app runs freeform searches using its bundled index. The public [Databricks receipt](../demo/public/databricks-retrieval.json) lets visitors inspect recorded managed queries without logging into a workspace or keeping a managed endpoint running. The managed run uses approximate nearest-neighbor retrieval with 384-dimensional vectors and five results per question. Its scores describe vector matches. Unsupported questions can still retrieve neighbours. The app's answer check and abstention rules run separately.

## Repeat the managed run

Use an existing account that you have independently confirmed is **Free Edition** in the workspace UI. A paid workspace can also have a 2X-Small warehouse. The command checks the host, warehouse size and free endpoint slot; those checks cannot determine the account's billing tier. Free Edition provides one search endpoint and one small SQL warehouse. Run the drill when the workspace's single pipeline slot is available. You need the official Databricks CLI authenticated with a named profile, Python 3.12 and the app's pinned demo dependencies. [Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations) · [AI Search API](https://docs.databricks.com/api/vector-search/v1/index)

From the repository root, install the demo dependencies in a virtual environment. Set the three shell variables to your Free Edition profile, workspace URL and existing warehouse ID.

```sh
python -m pip install -r demo/requirements.txt
python databricks/verify_search.py \
  --profile "$DATABRICKS_PROFILE" --free-edition-host "$FREE_WORKSPACE_HOST" \
  --warehouse-id "$WAREHOUSE_ID"
```

The default run measures all 16 original questions and 26 challenge questions and writes `demo/public/databricks-retrieval.json`. Pass `--query "How long does voice calibration take?"` to search for another question and print its receipt. Use `--output path.json` to choose a different destination. Query timings include the CLI process and round trip to the workspace. They exclude local query-vector encoding and index provisioning.

To measure exact cosine search over the same Delta table while AI Search provisions its serving compute, add `--sql-output demo/public/databricks-sql-retrieval.json`. The SQL warehouse ranks all passages for all benchmark questions in one statement. The [SQL receipt](../demo/public/databricks-sql-retrieval.json) contains the provider-issued statement ID and each returned passage and score. Verify these scores and top-five boundaries locally with `python databricks/check_receipt.py --sql`. Use `python databricks/check_receipt.py` to validate the AI Search receipt's corpus and benchmark labels.

For a shorter managed rerun, add `--sql-only` to the operator command. This path uses the existing warehouse, returns the exact SQL ranking and skips AI Search provisioning. It accepts the same `--query` option and removes its temporary source table when finished.

Each run uses a unique name in `workspace.contextroute_search`. Its cleanup removes the temporary index, endpoint and source table. A warehouse that the command found stopped is stopped again when idle. If another session has joined it, the existing auto-stop setting handles it. The empty project schema can be reused. Standard Docker and CI checks run against the bundled corpus and receipt without logging into Databricks.
