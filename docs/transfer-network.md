# The PS5 reconnects without starting the upload

If the command connection opens repeatedly but no data connection arrives on TCP port 1005, check that the computer and PS5 are on the same home network and that client isolation is disabled. Guest Wi-Fi may isolate devices. IPv6 must be enabled on the adapter connected to the console.

On a trusted Windows home network using the Private profile, a firewall rule can allow Save Garage to receive the PS5's connections from the local subnet: its control connection on TCP port 1004 and its data on TCP port 1005. If Windows Firewall is blocking this connection, open PowerShell as administrator in the extracted Save Garage folder and run:

~~~powershell
$program = (Resolve-Path -LiteralPath '.\app\python\python.exe' -ErrorAction Stop).Path
New-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005' -Direction Inbound -Action Allow -Program $program -Profile Private -Protocol TCP -LocalPort 1004-1005 -RemoteAddress LocalSubnet
~~~

Since 1.52.0, on Windows, the Pair step reads Windows Firewall's inbound rules (read only) and, when TCP 1004-1005 or UDP 1006 isn't allowed for Save Garage on the Private profile, offers **Allow Save Garage through Windows Firewall** (experimental). Only when clicked, it runs `netsh advfirewall firewall add rule` for both rules (`Save Garage PS5 TCP 1004-1005` and `Save Garage PS5 UDP 1006`, program Save Garage's own Python or executable, profile Private, remote addresses on the local subnet) in one elevated `netsh -f` run, through PowerShell's `Start-Process -Verb RunAs`, so Windows shows its UAC prompt. It also says when the network profile is Public and when Windows Security Center lists another firewall (Avast, Norton and others).

Keep Save Garage open, then search again on the console. A line containing `[data] connection from` in the transfer log indicates that the connection reached the data listener.

To remove the rule:

~~~powershell
Remove-NetFirewallRule -DisplayName 'Save Garage PS5 TCP 1004-1005', 'Save Garage PS5 UDP 1006', 'Save Garage PS5 data TCP 1005' -ErrorAction SilentlyContinue
~~~

The rule in versions before 1.37.2 covered TCP 1005 only; the command above removes that one too.

# The PS5 shows a network error as soon as Save Garage is picked

Some PS5s (so far hardware-3 consoles on system software 14.23, such as the PS5 Pro and Slim) ask to get the save over IPv6. Save Garage then gives them the computer's link-local IPv6 address for the data, which some home networks, often on Wi-Fi, don't carry. Versions before 1.31.0 gave every PS5 the IPv4 answer instead. To try that, turn on **Send over IPv4** on the Send back step (Experimental). Show details lists how far the PS5 got: that it searched for Save Garage, its control connection, which answer it got, and its data connection.

# "This transfer needs IPv6 on the local network"

The PS5 asked for the newer kind of answer, with its data over IPv6, and the network adapter this computer uses for the PS5 has no IPv6 address. Show details then reads "The PS5 asked for the newer kind of answer: its data comes over IPv6." Do one of these, then search again on the PS5 and pick Save Garage:

1. Turn on IPv6 for the adapter the page names. On Windows: press Win + R, open `ncpa.cpl`, open that adapter's properties and tick Internet Protocol Version 6 (TCP/IPv6). On a Mac: System Settings, Network, the connection, Details, TCP/IP, and set Configure IPv6 to Automatically or Link-local only. On Linux: set the connection's IPv6 to automatic or link-local.
2. Or switch on **Send over IPv4, the way older versions did** (Experimental). It is on the Send back step, under the numbered steps and above **Send save to PS5**. The page's message has a button that switches it on and starts the send-back again.
