# Recorded source snapshots

`pre-endurance` retains LF-normalized source bytes from Git commit `d4f2e4d` for historical evidence checks. Filenames include a short digest. Each verifier compares the full SHA-256 of the decompressed bytes at its allowed source path with the specific digest in the original experiment. The current implementation remains the default when its digest matches. A new receipt cannot use the legacy snapshot unless all 256 digest bits match.

`primary-bridge.zip` retains the source versions of `gazebo_bridge/network_mission.py` and `gazebo_bridge/native_campaign.py` used for the first complete native Endurance comparison. Their hashes match the primary mission and native launcher receipts. The receiving-station extension added an optional route parameter to these files after those captures.
