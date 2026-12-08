# Two-site acceptance probes

Run from a Mac on the trusted LAN being tested. The required argument names
the client LAN. The probe checks that the IPv4 default route uses the
registered gateway and that its interface has one address in the registered
LAN. It checks the route to each destination before binding the direct probe
to that client address. A wrong or unreadable source route stops the probe
before any network requests.

```sh
just --no-dotenv site-acceptance lehigh controls
just --no-dotenv site-acceptance lehigh baseline
just --no-dotenv site-acceptance newark shared
```

| Stage | Checks |
| --- | --- |
| `controls` | Public A lookup and HTTPS at `example.com`, plus exact DNS and HTTP for the local Home Assistant. |
| `baseline` (default) | Controls plus the opposite site's Home Assistant, Newark's static and protected wiki, and a known-negative `home.arpa` name. Cross-site rows are observations. The probe also addresses a UDP and a TCP question for the opposite HA name to the opposite gateway. |
| `shared` | Controls plus required cross-site DNS and service results, including the private negative DNS control. The protected wiki must present a trusted certificate and return its anonymous authentication redirect. |

The system lookup uses the client's ordinary OS resolution path. `dns_udp`
and `dns_tcp` query the named gateway explicitly. The UDP check reports
truncation without retrying over TCP. `dhcp_dns` records whether the observed
lease advertised the gateway as its DNS resolver. Fixed-IP clients can
produce a baseline. A DHCP advertisement is separate from the OS lookup
because the client may have resolver overrides.

`tcp`, `tls` and `http` measure the service at its expected address,
independently of the DNS result. HTTP uses the service hostname and only
requests the root. HTTPS keeps the hostname for certificate verification and
SNI. Redirect responses are recorded without following them. HTTP bodies and
headers are discarded. An anonymous redirect establishes the entry path for
a later signed-in browser check.

Standard output is schema-versioned JSON. It records the explicit source
site, stage, target names, result codes and HTTP status. It omits client
addresses, DNS answer addresses, raw tool output, response bodies and
credentials. Any required failure results in exit 1 and `ok: false`.
`observed` rows describe what happened without contributing to `ok`.

Every run marks `destination_observation` as `not_collected`. For cross-site
acceptance, correlate the named query or connection at the expected
destination with a narrow capture or service log. Confirm the resolver that
actually received the DNS query and the address the service saw. A network
device can redirect a DNS query addressed to the opposite gateway.
Keep any captures in private evidence. Repeat from the other trusted LAN for
the reverse direction.
