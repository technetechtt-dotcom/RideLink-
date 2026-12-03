# Boarding and administrator authentication
Set BOARDING_SECRET to a cryptographically random secret of at least 32 bytes in Render. Keep it stable; rotation changes outstanding codes. Each accepted booking gets a new nonce. The passenger (or guest capability holder) sees the six-digit code. Drivers must enter it; attempts are rate limited. Existing accepted bookings without a nonce require cancellation and rebooking or a separately audited migration.

Production administrators must provide a TOTP code using ADMIN_TOTP_SECRET, a random Base32 secret of at least 20 decoded bytes enrolled in an authenticator app outside RideLink. Never commit this secret. This deployment-wide bootstrap secret is an interim single-administrator mechanism, not per-account MFA enrollment or recovery. Revoke existing administrator sessions before enabling it.

Journey counts are recorded platform outcomes, not externally verified safety scores. No emergency monitoring or legal certification is implied.
