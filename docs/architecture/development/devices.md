# Adding a device

> What a device is in this model today, and where a new one would plug in. Nothing on
> this page is built: it is the map for whoever adds the first one. The profiles
> themselves: [SimBench profiles](../../using/data/profiles.md).

## What a participant has now

A participant's loads and generators, whatever their class (household, farm, heat
pump, charger, PV), are **fixed profiles**: they add to its demand $D_t$ and generation
$G_t$ ([`profiles_from_elements`](../../../core/market/agent/der.py#L93-L125)). Its one
**flexible device** is the battery, and the agent does not control it directly. In
every market step:

1. **Limits.** The battery's room this step ([`battery_room`](../../../core/market/agent/der.py#L184-L188))
   widens what the participant may sell or buy ([P1] eq. 15,
   [`max_sell_kwh`, `max_buy_kwh`](../../../core/market/agent/der.py#L190-L208)).
2. **Order.** The agent picks its order as a share of those limits.
3. **Clearing.** The market matches the orders.
4. **Dispatch.** A rule settles the battery with what was actually traded: a surplus
   charges it, a deficit discharges it ([P1] eq. 16,
   [`settle`](../../../core/market/agent/der.py#L253-L285)).
5. **Power flow.** The grid sees the result.

The device is dispatched after the market, by a rule, on the energy the market left;
the agent's only decision is the order.

## Three kinds of device

| Kind | Example | What it takes |
|---|---|---|
| **Uncontrolled** | Heat pump or charger on its SimBench profile | Nothing: it counts as soon as a participant owns the element ([placement.py](../../../core/config/placement.py)) |
| **Flexible, dispatched by a rule** | An EV that may charge any time it is plugged in; a heat pump with a tank | The battery's pattern below: a state, its room in the limits, its rule in the settlement |
| **Controlled by the agent** | The agent sets the charger's power | A second decision after clearing, so a new step structure in [MarketEnv](../../../core/env/market_env.py) ([below](#why-not-let-the-agent-control-it)) |

## A flexible device, following the battery

| Part | The battery today | A new device |
|---|---|---|
| Setup | [`BatterySetup`](../../../core/config/scenario.py#L73-L87) in the scenario; from a SimBench storage unit by [`storage_battery`](../../../core/config/placement.py#L49-L63) | A setup record, filled from its SimBench element by `placement.py` |
| Profile | Storage elements are left out of $D_t$ and $G_t$ | Leave the element out the same way, so it is not counted twice |
| State | [`Battery`](../../../core/market/agent/battery.py): energy, state of charge, `reset` | Its own: an EV's energy and whether it is plugged in; a tank's stored heat |
| Room | `chargeable_kwh`, `dischargeable_kwh` → eq. 15 limits | Added to the same limits: an EV's chargeable energy while it is plugged in |
| Must-serve | – | What it cannot defer (heat the house needs now, the energy an EV needs before it leaves) is added to $D_t$ |
| Dispatch | Surplus charges, deficit discharges, in `settle` | Its rule in `settle`, in a stated order with the battery's |
| Observation | State of charge and room as signals ([signals.py](../../../core/market/signals.py#L336-L355)) | Its state as signals, if the agents should see it |
| Results | `charge_kwh`, `discharge_kwh`, `soc` in the step tables ([What a run saves](../../reference/files.md)) | Its columns in the same tables |

An EV is then a battery that is connected only part of the day; a heat pump with a tank
is a thermal battery with a demand it must meet.

## Why not let the agent control it

The order is placed before the market clears, so a device setpoint chosen with it
would be fixed before the agent knows what it traded. Controlling a device well needs
the clearing's outcome: a second decision after it, by the same agent in a second
sub-step or by a separate controller. That changes the environment's step, its
observation and its reward, which is a design of its own, not an option of this one.
