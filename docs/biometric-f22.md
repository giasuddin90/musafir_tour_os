# Fingerprint attendance with the ZKTeco F22 (ADMS cloud push)

The F22 sends every fingerprint punch straight to Musafir Travel OS over the internet, a few seconds
after it happens. The device opens the connection itself, so the office needs no port forwarding, no
VPN and no PC left running. One device per branch, or more than one in a branch, all work the same way.

```
 F22 at the office ──(internet, HTTP)──▶ Nginx ──▶ Django /iclock/… ──▶ stored punches
                                                                          │
                                         Celery task: rebuild the day ◀───┘
                                                                          │
                                         HR › Attendance (source "Biometric device")
```

Setup has three parts, in this order:

1. [In the software](#1-in-the-software-hr): make the IDs match and register the device.
2. [On the server](#2-on-the-server-one-time): let the device reach `/iclock/` (one time, by whoever runs the server).
3. [On the device](#3-on-the-f22): enrol fingerprints and point the device at the server.

---

## 1. In the software (HR)

### 1.1 Make employee codes and device IDs the same

The device knows people only by a number (the **User ID** you type when you enrol a fingerprint). The
system matches that number to the employee's **Code** (HR › Employees › edit). They must be exactly the
same text.

- Most F22 firmware accepts **digits only** for the User ID. The demo data uses codes like `MT-001`:
  if yours look like that, change them to numbers (for example `1001`, `1002`, …) before enrolling, or
  the punches will not match anyone.
- Don't use leading zeros on one side only: `0101` and `101` are different IDs.
- Write the list down (code, name): you'll need it at the device.

### 1.2 Register the device

1. Find the serial number on the device: **Menu › System Info › Device Info › Serial Number**
   (it's also on the label at the back).
2. In the software go to **HR › Attendance › Devices › Add**.
3. Fill in:
   - **Name**: where the device is, for example "Dhaka front desk".
   - **Serial number**: exactly as shown on the device. Capitals and spaces don't matter.
   - **Branch**: the branch the device is in.
   - **Allowed IP**: optional. If the office internet has a **static public IP**, enter it, and the
     server will refuse anything claiming to be this device from any other address. Leave it empty if
     your ISP changes the IP.
   - **Active**: ticked.
4. Save. "Last connected" shows **Never** until the device calls in.

Only HR staff (roles with the HR permissions) see the Devices page; everyone else gets "page not found".

### 1.3 What the software does with the punches

- **Check-in** is the first punch of the day and **check-out** is the last one, from any device. People
  don't need to press the in/out keys; the device's state key is stored but not used.
- One punch only gives a check-in and no check-out yet. Punches that arrive later rebuild the day.
- **Late** and **left early** come from the employee's shift and the grace minutes in HR policy, exactly
  as for manual entries.
- **A day HR entered by hand is never overwritten** by the device: HR's entry wins. If a manual entry
  is wrong, correct its times by hand.
- Punches for an ID that matches no employee, for a future date (wrong device clock) or from before the
  employee joined are kept but don't create attendance. Fix the code or the clock and the next punch
  for that day rebuilds it.
- The same punch sent twice is stored once.
- Fingerprint templates and user lists from the device are **not** stored on the server, only punches
  (ID, date and time).

### 1.4 Alerts

Every hour from 10:00 to 18:00 on working days (not on the weekly days off in HR policy), the system
checks every active device. If one hasn't called in for **30 minutes**, or has never connected, HR
staff get a notification ("Attendance device offline"), once per device per day. A device that is on
and online calls in every 30 seconds, so this usually means a power cut, a network problem or a changed
setting.

---

## 2. On the server (one time)

Done by whoever runs the production server.

### 2.1 Address the device will use

Use the **domain name** of the system (for example `erp.musafirtours.com`), not the raw IP, so a server
move doesn't mean reconfiguring every device. The domain must be in `ALLOWED_HOSTS` in `.env`. If you
must use an IP address, add the IP to `ALLOWED_HOSTS` too, or Django answers 400.

### 2.2 HTTP or HTTPS

Most F22 firmware speaks only **plain HTTP**, and a device does not follow redirects. Django is already
set to answer `/iclock/` without redirecting to HTTPS (`SECURE_REDIRECT_EXEMPT` in `core/settings.py`).
Nginx must do the same. Keep redirecting everything else on port 80 to HTTPS:

```nginx
server {
    listen 80;
    server_name erp.musafirtours.com;

    # ZKTeco ADMS push: plain HTTP, no redirect, small bodies only.
    location /iclock/ {
        client_max_body_size 2m;
        proxy_pass http://127.0.0.1:8000;      # the Gunicorn upstream
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto http;
    }

    location / {
        return 301 https://$host$request_uri;
    }
}
```

`X-Forwarded-For` must be set to `$remote_addr` (not appended), because the "Allowed IP" check reads the
first address in it.

If your device firmware shows an **HTTPS** switch in Cloud Server Setting, turn it on, use port 443 and
skip the port-80 block above: that's safer.

After editing: `nginx -t && systemctl reload nginx`.

### 2.3 Background jobs

Punches are turned into attendance days by a Celery task, and the offline alert is a Celery beat job
(`hr.tasks.alert_silent_devices`). The worker and beat must be running, as for every other job.

### 2.4 Check it from outside

From any computer (replace the serial with a registered one):

```bash
curl -i "http://erp.musafirtours.com/iclock/cdata?SN=YOURSERIAL&options=all"
```

You should get `200` and text starting `GET OPTION FROM: YOURSERIAL`. An unregistered serial gets `404`.

---

## 3. On the F22

Menu names can differ slightly between firmware versions. Ask the seller to show you
**Cloud Server Setting** before buying: if it's missing, the firmware has no ADMS and needs an update.

### 3.1 Date and time

**Menu › System › Date Time**: set the correct date and time for Bangladesh (GMT+6) and the 24-hour
format. A wrong clock puts punches on the wrong day. Check it again after a long power cut.

### 3.2 Enrol staff

For each person, **Menu › User Mgt › New User**:

- **User ID**: the employee's code from the software (digits only, see 1.1).
- **Name**: optional (it's not sent to the server).
- **Fingerprint**: enrol **two fingers** (for example both index fingers), so a cut or dirty finger
  doesn't lock the person out.
- **User Role**: normal user. Make one or two managers **Super Admin**, so not everyone can open the menu.

Leave cards and passwords off unless you need them: a card can be used by someone else.

### 3.3 Network

Wired (recommended): **Menu › COMM › Ethernet**

- **DHCP**: on (or a fixed IP from your office router, if you prefer).
- Plug the cable into the office router and check that the network icon appears on the screen.

Wi-Fi (only if your unit has the Wi-Fi option): **Menu › COMM › Wireless Network**, pick the office
network and enter its password.

### 3.4 Cloud server (ADMS)

**Menu › COMM › Cloud Server Setting**:

| Setting | Value |
|---|---|
| Enable Domain Name | **ON** |
| Server Address | the system's domain, for example `erp.musafirtours.com` (no `http://`, no path) |
| Server Port | **80** (or **443** with HTTPS on, see 2.2) |
| HTTPS | ON only if the firmware has it and the server is set up for it |
| Enable Proxy Server | **OFF** |

Save and go back to the main screen. Within a minute a **cloud icon** should appear on the screen, and
in the software **HR › Attendance › Devices** shows a time under "Last connected".

### 3.5 Test

1. Punch with an enrolled finger.
2. Within a few seconds, "Last punch" on the Devices page updates.
3. On **HR › Attendance** for today, that employee shows a check-in with source "Biometric device".

---

## Troubleshooting

| What you see | Likely cause | What to do |
|---|---|---|
| No cloud icon on the device | No network, wrong address, or proxy on | Check the cable/Wi-Fi icon, the server address (domain only), port 80, proxy OFF |
| Cloud icon, but "Last connected" is Never | Serial not registered, inactive, or IP doesn't match | Compare the serial on the Devices page with Device Info; clear "Allowed IP" to test |
| "Last connected" updates, "Last punch" doesn't | Punches not reaching the server | Restart the device; check its clock isn't far in the future |
| "Last punch" updates, attendance doesn't | User ID doesn't match any employee code, or the day was entered by hand | Fix the code in HR › Employees, or remove the manual entry |
| Check-in on the wrong day | Device clock wrong | Set Date Time (3.1) |
| Offline alert every day at 10:00 | Device switched off at night and not on in the morning, or network down | Put the device and router on a UPS |
| `400 Bad Request` in the server log for `/iclock/` | Address not in `ALLOWED_HOSTS` | Add the domain (or IP) to `ALLOWED_HOSTS` |

Server logs show refused requests as `ADMS request refused: serial=… ip=…`.

## If the network is down for a long time

The device keeps every punch in its own memory (the F22 holds up to 100,000 records) and sends what it missed when the
connection comes back, so nothing is lost. As a last resort, HR › Attendance › Import from device
accepts a CSV of `employee code, date, time`.

## Security notes

- The ADMS protocol has **no signature or password**: a request is trusted only because it carries a
  registered serial number. This is the one inbound endpoint that can't verify a signature like the
  WhatsApp/Messenger webhooks do. The protections are:
  - only registered, active serials are accepted; everything else gets 404;
  - "Allowed IP" pins a device to the office's static IP when you have one;
  - only punches are stored (user lists and fingerprint templates are ignored);
  - the server never sends commands to the device;
  - a day entered by HR is never overwritten.
- Don't put the serial number in screenshots or messages shared outside HR.
- If a device is lost or replaced, untick **Active** for it straight away.

## For developers

| Piece | Where |
|---|---|
| Protocol parsing and the handshake reply | `hr/adms.py` |
| Endpoints `/iclock/cdata`, `/iclock/getrequest`, `/iclock/devicecmd`, `/iclock/ping` | `hr/views_device.py`, `hr/urls.py` |
| Device lookup, storing punches, rebuilding days, offline alert | `hr/services.py` (biometric push section) |
| Celery tasks | `hr/tasks.py` |
| Models `BiometricDevice`, `AttendancePunch` | `hr/models.py` |
| Device pages | `hr/views.py` (`Device*View`), `hr/forms.py` (`BiometricDeviceForm`) |
| Tests | `hr/tests/test_device_push.py` |

Simulate a device locally (register a device with serial `TEST01` and an employee with code `1001`):

```bash
curl -i "http://127.0.0.1:8000/iclock/cdata?SN=TEST01&options=all"
printf '1001\t2026-12-07 09:05:00\t0\t1\t0\t0\t0\n' | curl -i --data-binary @- -H 'Content-Type: text/plain' "http://127.0.0.1:8000/iclock/cdata?SN=TEST01&table=ATTLOG&Stamp=1"
```
