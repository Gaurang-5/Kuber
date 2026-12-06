# Public-release audit

The audit began from sanitized foundation `68da97999b9899e4e882b85ca73abaedcf87dcdc`. All three remote branches pointed to that commit. No tags or GitHub release assets were present. All reachable content was reviewed, including the sanitization inventory and third-party notices.

No credentials, secret environment files, restricted datasets, private model artifacts, personal absolute paths, confidential logs, or unnecessary binaries were found. The only retained data files are empty CSV templates; tests construct synthetic inputs. Historical technical reports contain aggregate results and source hashes, not bundled private datasets. Standard Git author name and email metadata remain in history.

Ucronia, provider seed datasets, maps, images and other uncertain assets were excluded in full. No retained vendored third-party code or asset depends on an unverified redistribution permission. Python dependencies are installed separately and retain their package licences. Source links and provider interface descriptions do not grant data redistribution rights.

No first-party open-source licence is present, and none was added. Public visibility does not grant unrestricted reuse or redistribution rights. This is a public source repository with a fork-and-pull-request contribution workflow, not a claim of an open-source licence.

The public setup change adds only documentation and a minimal GitHub Actions workflow. Both engines remain unchanged from the sanitized foundation. CI runs unprivileged pull-request code with read-only contents permission, no persisted checkout credentials, no repository secrets, and pinned official action revisions. Private-data integration is explicitly disabled in CI. The required status check is enabled only after a successful observed GitHub run.

Security scanning is heuristic and not proof against every possible secret encoding. Remote visibility, final branch refs, CI conclusions and branch protection are verified by the maintainer after configuration and recorded in the external release report. The original development repository and its remote are not changed.
