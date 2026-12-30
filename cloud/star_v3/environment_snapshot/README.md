# Overnight AWS environment snapshot

Captured from the running c7i.2xlarge worker `i-0a06679a23c9a89b1`, us-east-1, on 6 November 2026. `captured-at.txt` records UTC capture time. These are measured environment files, not a proposed dependency set. No environment variables or credentials were collected.

Cloud copy: `s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/009-environment/`.

Deployment receipt: SSM `23f3ef71-eaec-4486-9862-bd232d2ba976`, successful. Analysis-only source v9 SHA-256: `179874a4954c175435824550a39bbc70a44927925afd5c31eed12bb51d5dea7b`. Active training continued with its prior loaded source; this update did not restart it or change models/configurations.

Verification: 23 collected tests, 22 passed, one Windows-only test skipped, zero failures/errors. `verification-summary.json` derives from the actual cloud JUnit XML. The original XML is in the S3 directory and the local `artifacts/star-v3/009-environment/` mirror. `SHA256SUMS.txt` preserves hashes of the original cloud filenames, including that XML.

Follow-up SSM `3f7f83b1-3b6e-40b3-bb5a-8a4e51cd69f1` confirmed v9 regenerated a snapshot of 387 completed runs, 56 paired AP comparisons, and 47 incomplete pairs at 22:32 IST. Both independent training processes and `star-analysis-v9` remained active. These counts are a snapshot, not completion of the full matrix.

The normal queue deadline causes shutdown earlier than the hard timer, approximately 07:25–07:28 IST on 7 November. The independently installed hard timer caps the instance at 07:38:06 IST. EC2 instance-initiated shutdown is `terminate`; its encrypted 60 GB gp3 root volume has `DeleteOnTermination=true`. Analysis has its own earlier bounded deadline and saves atomic completed comparison files before final synchronization. The last few newly completed training runs may require analysis regeneration in the next session.
