# Execution architecture

An engineer selects a declared cargo profile and a route. The console starts a new experiment or inspects a retained record. It reconstructs the vehicle display from that experiment's observations. A zipped export carries the configuration, outcome and available traces for each policy. [Operator guide](OPERATOR.md)

| Component | Implemented responsibility | Verified environment |
|---|---|---|
| GuardianLab starter CLI and independent plant | The thirteen-field input retains its five-field decision and reason codes. The plant advances speed and position with finite dynamics. Campaigns generate each policy's observations from its own trajectory. | Windows and host CI. [Starter contract](STARTER_CONTRACT.md) |
| Gazebo host | DART steps a wheeled articulated rover. Wheel drive and steering use finite efforts. Observations include pose, velocity, roll/pitch, estimated slip, geometric wheel gaps and stop-line crossings. MuJoCo provides a separate contact-force fixture. | Windows x86-64. [Mechanics](MECHANICS.md) |
| Host bridge | The route follower makes a nominal request from the current observation. The bridge numbers state datagrams, records sends and receives and applies accepted commands through finite actuation. It enforces expiry independently of the command producer. | Windows closed loop. [Curved network missions](NETWORK_MISSION.md) |
| Periodic C++ governor | LW1 controls the straight braking approach. LW2 controls governed speed, curvature and separate acceleration and braking limits on the curved route. Start-up and recovery require fresh valid state and a resume condition. | Windows loopback and portable unit checks. Native QNX run remains open. [LW2](ROUTE_NETWORK.md) |
| QNX receiver and periodic governor | The target implementation isolates reception using Neutrino IPC. A timer pulse drives the governor independently of incoming state. The native timeout fixture exercises a recipient that hangs after receiving a request. | Target-specific source prepared. [Native runbook](QNX_RUNTIME.md) |

The tested live path is Gazebo observation → sequenced UDP state → separate compiled governor process → sequenced UDP command → host expiry check → wheel forces → next Gazebo observation. For target deployment the C++ process moves to the verified guest IP. LW1 and LW2 use explicit wire serialization. The offline direct-Gazebo comparison calls the route CLI, and the starter campaign runs its own one-dimensional plant. Their metrics have separate evidence directories.

## Time and faults

Simulation ticks measure motion and mission duration. Host monotonic time controls the actuator lease. The receiver/governor uses its own monotonic clock for local supervision. A response references the originating sample, run and sequence. Host expiry is bounded from the associated state send. Reordering, replay or a delayed response cannot renew a newer command. Protocol-specific recovery, bounds, units and admission decisions are in the [LW1 contract](PROTOCOL.md) and [LW2 contract](ROUTE_NETWORK.md).

The fixed envelope admits all three cargo profiles. Adaptive uses the selected profile's mass distribution. Nominal is an ablation. Analytical margin, physical rollover, contact observations, collision, stopped-short and mission completion are separate observations. A fallback after loss of the producer is attributed to the host, and a trial that safely stops short remains incomplete. [Closed-loop measurements](../results/gazebo_network/report.md) · [Search and reduction](../results/rollover_search/report.md)
