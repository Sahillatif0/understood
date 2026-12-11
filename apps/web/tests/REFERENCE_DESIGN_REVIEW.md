# Understood reference design review

The five views run in the existing workspace at `http://127.0.0.1:3005`. Start the API on port 8001 with source sharing disabled, then start Next with `PORT=3005` and `UNDERSTOOD_API_ORIGIN=http://127.0.0.1:8001`. For a fresh setup, follow the repository README for PostgreSQL, migrations, and ingestion.

Indexed revisions used for acceptance:

| Project      | Public source                                 | Commit                                     |
| ------------ | --------------------------------------------- | ------------------------------------------ |
| Conduit      | gothinkster/react-redux-realworld-example-app | `ee72eba4056392c95a27bc48d385d3f54ba38a18` |
| Haqdaar      | saim-x/haqdaar                                | `f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f` |
| Humanize     | python-humanize/humanize                      | `4816b4628454a575df508c6b4e2eecd6fe47803b` |
| Flask        | pallets/flask                                 | `49943b5a94413a530761350f04e896f76e8d620e` |
| ItsDangerous | pallets/itsdangerous                          | `672971d66a2ef9f85151e53283113f33d642dabd` |

From `apps/web`, run `python tests/reference_design_smoke.py` with Python Playwright and its Chromium installed. The script opens the workspace at reference, laptop, and mobile widths. It checks source jumps, depth continuity, practice and comparison controls, and the role-free library atlas. It writes screenshots to `test-results/design-redesign`.

- **Feature Atlas.** Select Conduit, filter to Signed in, and select New Post. The preview uses the indexed editor action and the client redirect. Its labels and available features follow the indexed source, so they differ from the reference inventory.
- **Journey Map.** Open Haqdaar → Apply Wizard → Start walkthrough. The source-linked journey has a document waypoint and a retake branch. The return to document inputs is navigation inside the lesson. The artwork uses reusable SVG objects and omits the reference's scenic details and any paths without evidence.
- **Prediction Lab.** Open Humanize → Callable functions → naturalsize → Start walkthrough → Walk through this function. The practice shows a bounded binary-size illustration with a linear 0–2,048-byte ruler. The conversion hint and any correctness feedback appear after checking. The exercise uses the shared workspace chrome and does not run the repository's formatter.
- **Compare Outcomes.** On the Haqdaar journey choose Add documents → Try this step. Check a prediction to open the comparison. The slider and focus buttons change the selected synthetic outcome. “Ready to review” describes only this check. The specimen art and control placement are simplified versions of the reference.
- **Follow the Request.** Select Flask and search indexed code for `request.form title body`. Open `examples/tutorial/flaskr/blog.py:60–83` and walk through the function. Its form reads, POST guard, and insert have distinct waypoints. The pane shows highlighted indexed source and uses the actual conditional branches. It omits invented payload values and runtime confirmation.
