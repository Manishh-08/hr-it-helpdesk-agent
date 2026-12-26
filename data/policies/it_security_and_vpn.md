# AcmeCorp IT Security and VPN Policy

**Effective Date:** January 1, 2026  
**Policy Owner:** Information Security (`security@acmecorp.com`)

## Multi-Factor Authentication (Okta MFA)
**Okta MFA is mandatory** for every AcmeCorp employee, contractor, and service account accessing corporate email, Git repositories, cloud consoles, HR portals, or internal dashboards. Employees must enroll a phishing-resistant factor (hardware security key or Okta Verify FastPass with biometrics) within 24 hours of onboarding. SMS-based one-time passwords are deprecated and permitted only as a temporary recovery fallback approved by IT Support.

## Corporate VPN Setup (WireGuard and Cisco)
All remote access to internal databases, staging environments, and private APIs must pass through the corporate VPN. AcmeCorp standardizes on two approved VPN clients:
- **WireGuard VPN** (primary recommended client for macOS and Linux engineering workstations)
- **Cisco AnyConnect VPN** (supported fallback and Windows enterprise client)

VPN configuration profiles and client certificates are distributed via Okta self-service and Jamf/Intune MDM. Certificates rotate every **90 days**; employees will receive an automated reminder 7 days before expiry and can raise an IT ticket if rotation fails. Split-tunneling is disabled for production access.

## Password and Credential Hygiene
Corporate credentials managed through Okta must follow strict complexity rules:
- Minimum length of **14 characters** (passphrases strongly encouraged).
- Rotation required immediately if compromise is suspected; forced annual rotation applies to privileged admin accounts.
- Reuse of the last **12 passwords** is blocked automatically.
- Secrets, API keys, and passwords must never be committed to source control or pasted into chat tools. Employees must store shared operational credentials exclusively in **1Password Business**.

## Lost or Stolen Device Reporting
Any lost, misplaced, or stolen company laptop, phone, or hardware security key must be reported **within 2 hours** of discovery. Immediately email **`security@acmecorp.com`** (or call the 24x7 Security Operations hotline) with your employee ID, device model, last known location, and time of loss. Information Security will immediately trigger remote MDM lock, revoke active Okta sessions, and initiate a replacement workflow. Delays beyond 2 hours without reasonable cause may result in disciplinary review.

## Endpoint Protection and Software Updates
All company-issued laptops are enrolled in CrowdStrike Falcon endpoint protection and full-disk encryption (FileVault on macOS, BitLocker on Windows). Operating system security patches must be installed within **7 days** of release. Disabling antivirus agents, MDM profiles, or screen locks (set to 5 minutes idle) is strictly prohibited.
