# The PS5 reconnects without starting the upload

If the command connection opens repeatedly but no data connection arrives on TCP port 1005, check that the computer and PS5 are on the same home network and that client isolation is disabled. Guest Wi-Fi may isolate devices. IPv6 must be enabled on the adapter connected to the console.

On a trusted Windows home network using the Private profile, a firewall rule can allow Save Garage to receive the PS5's connections from the local subnet: its control connection on TCP port 1004 and its data on TCP port 1005. If Windows Firewall is blocking this connection, open PowerShell as administrator in the extracted Save Garage folder and run:

~~~powershell
$program = (Resolve-Path -LiteralPath '.\app\python\python.exe' -ErrorAction Stop).Path
New-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005' -Direction Inbound -Action Allow -Program $program -Profile Private -Protocol TCP -LocalPort 1004-1005 -RemoteAddress LocalSubnet
~~~

Since 1.52.0, on Windows, the Pair step reads Windows Firewall's inbound rules (read only) and, when TCP 1004-1005 or UDP 1006 isn't allowed for Save Garage on the Private profile, offers **Allow Save Garage through Windows Firewall** (experimental). Only when clicked, it runs `netsh advfirewall firewall add rule` for both rules (`Save Garage PS5 TCP 1004-1005` and `Save Garage PS5 UDP 1006`, program Save Garage's own Python or executable, profile Private, remote addresses on the local subnet) in one elevated `netsh -f` run, through PowerShell's `Start-Process -Verb RunAs`, so Windows shows its UAC prompt. It also says when the network profile is Public and when Windows Security Center lists another firewall (Avast, Norton and others).

Since 1.53.0, when an enabled inbound Block rule covers those ports (on the Private profile, or on the profile a network uses now, so a Public network's block rules count while it is Public), the Pair step names each one as wf.msc shows it, with its program, ports, profile, group and where it comes from. Such a rule is often a broad one (program Any, from a security suite, a VPN, a game or group policy), so wf.msc lists nothing under Python. To turn one off by hand: Windows+R, `wf.msc`, Inbound Rules, find the rule by its name, right-click it, Disable Rule. The button **Turn off these block rules** does the same for the rules this computer controls, only when clicked: one elevated PowerShell run (UAC prompt) of `Disable-NetFirewallRule` for exactly those rules, matched by their unique Name in the persistent store. It never deletes a rule, and it leaves group-policy and MDM rules alone, saying an administrator controls them. On a Public network the player can also choose **Also allow Save Garage on Public networks** (off by default), which adds `Save Garage PS5 TCP 1004-1005 Public` and `Save Garage PS5 UDP 1006 Public` (profile Public, local subnet only). For a third-party firewall Windows Security Center lists (Avast, AVG, Norton, McAfee, Bitdefender, ESET, Kaspersky, Comodo, ZoneAlarm), the card says where in it to allow Save Garage's python.exe.

Keep Save Garage open, then search again on the console. A line containing `[data] connection from` in the transfer log indicates that the connection reached the data listener.

To remove the rule:

~~~powershell
Remove-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005', 'Save Garage PS5 UDP 1006', 'Save Garage PS5 TCP 1004-1005 Public', 'Save Garage PS5 UDP 1006 Public', 'Save Garage PS5 data TCP 1005' -ErrorAction SilentlyContinue
~~~

The rule in versions before 1.37.2 covered TCP 1005 only; the command above removes that one too.

# The PS5 shows a network error as soon as Save Garage is picked

Some PS5s (so far hardware-3 consoles on system software 14.23, such as the PS5 Pro and Slim) ask to get the save over IPv6. Save Garage then gives them the computer's link-local IPv6 address for the data, which some home networks, often on Wi-Fi, don't carry. Versions before 1.31.0 gave every PS5 the IPv4 answer instead. To try that, turn on **Send over IPv4** on the Send back step (Experimental). Show details lists how far the PS5 got: that it searched for Save Garage, its control connection, which answer it got, and its data connection.

# "This transfer needs IPv6 on the local network"

The PS5 asked for the newer kind of answer, with its data over IPv6, and the network adapter this computer uses for the PS5 has no IPv6 address. Show details then reads "The PS5 asked for the newer kind of answer: its data comes over IPv6." Do one of these, then search again on the PS5 and pick Save Garage:

1. Turn on IPv6 for the adapter the page names. On Windows: press Win + R, open `ncpa.cpl`, open that adapter's properties and tick Internet Protocol Version 6 (TCP/IPv6). On a Mac: System Settings, Network, the connection, Details, TCP/IP, and set Configure IPv6 to Automatically or Link-local only. On Linux: set the connection's IPv6 to automatic or link-local.
2. Or switch on **Send over IPv4, the way older versions did** (Experimental). It is on the Send back step, under the numbered steps and above **Send save to PS5**. The page's message has a button that switches it on and starts the send-back again.

# Send-back on PS5 system software 14.40 never completes (issue #126)

On one PS5 on 14.40.00.05 the console opens the data connection, downloads the transfer catalogue (`0xb2`, file type 1), then sends `0x92` (Echo) with `body=4000000` and nothing else. Save Garage echoes what the console sends on `0x92`, as the earlier firmware expects, so it waits for those 4,000,000 bytes until the socket's 310 s timeout, and the console reports NW-102232-0. The console never asks for a save file (`0xb2` with file type 2), so pushing save bytes as the Echo's answer, as tried in the issue, isn't a send-back the console accepts, and its final header is refused.

Since 1.52.0 Show details has the Echo's lines: the size and flags the console asked for, and how many bytes came in how many records before it stopped (or that nothing came). Each record is now read at its own sequence number.

What is still needed to change the behaviour safely (older consoles need the Echo as it is):

1. A timestamped log from 1.52.0 of a failed send-back on 14.40, with Show details copied in full: the `echo request` line with its flags, and the `echo stopped` line.
2. A download (PS5 to PC) log from the same console, which shows how this firmware sends records.
3. The system software of a console where send-back works, for comparison.
4. Please don't try workarounds that cut the body short or change the GFP5 framing on a console whose only copy of the save is on the PC.
