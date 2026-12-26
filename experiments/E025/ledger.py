"""Strict event reconstruction for E025, without a controller, tariff, cache or input trace."""

from hashlib import sha256

from specsim.priced_replay import Reader, encode, integer, require, tokens


def layout(rows):
    """Count actual path lengths and visible pairs one query at a time."""
    widths, lengths, old = [], [], []
    vu = vk = 0
    for x in rows:
        h, c = x["h"], x["c"]
        depth = [*range(1, h + 1), *(h + len(p) for p in x["paths"])]
        vu += sum(depth)
        vk += sum(depth[c:])
        widths.append(len(depth))
        lengths.append(len(depth) - c)
        old.append(c)
    m, w, p, q = len(rows), max(widths), max(old), max(lengths)
    return dict(
        m=m,
        W=w,
        P=p,
        Q=q,
        u=sum(widths),
        k=sum(lengths),
        padded_u=m * w,
        padded_k=m * q,
        rect_u=m * w * w,
        rect_k=m * (p + q) * q,
        reuse=sum(old),
        visible_u=vu,
        visible_k=vk,
    )


class EventReader(Reader):
    def header(self):
        t = self.head["kv"]
        self.backend = t["backend"]
        self.lam, self.bump = t["lam"], t["bump"]
        terms = self.head["terms"]
        require(
            set(t) == {"backend", "lam", "bump"}
            and self.backend in ("K", "U")
            and integer(self.lam, 0)
            and integer(self.bump, 0)
            and (self.backend == "K" or not self.lam)
            and self.head["protocol"] == "priced-2"
            and self.head["rule"] in ("A", "L", "IT")
            and self.head["tau"] == 0
            and terms["replace"] == []
            and terms["d_quote"] == terms["d_exec"] == 1994,
            "E025 tariff",
        )
        self.live, self.pending, self.rounds, self.path_rows = {}, {}, [], []
        self.bumped = False
        super().header()

    def dispatch(self, k, q, **inputs):
        if k != "V":
            return super().dispatch(k, q, **inputs)
        require(not self.pending, "unresolved V")
        start = next(e for e in self.events[self.at :] if e["event"] == "start")
        rows = []
        for (i, src, prompt), member in zip(start["bindings"], inputs["inputs"], strict=True):
            prefix = member["prefix"]
            context = prompt + tokens(prefix)
            paths = [tokens(p[len(prefix) :]) for p in member["paths"]]
            version, c = self.live.get(i, (0, 0))
            require(not version or c + 1 == len(context), (self.case, self.step, i, "stale cache"))
            x = dict(
                case=self.case,
                owner=i,
                step=self.step,
                work=f"{self.step}.A.V",
                version=version,
                h=len(context),
                c=c,
                context=context,
                paths=paths,
            )
            rows.append(x)
            if self.backend == "K":
                self.pending[i] = x
        shape = layout(rows)
        key = sha256(encode([self.backend, rows])).hexdigest()
        timing = shape["rect_u"] if self.backend == "U" else shape["rect_k"] + self.lam * shape["reuse"]
        extra = self.step == self.bump
        self.bumped |= extra
        super().dispatch(
            k,
            dict(q, ticks=5000 + timing + int(extra)),
            kv=dict(rows=rows, shape=shape, key=key),
            **inputs,
        )
        self.path_rows.append(
            dict(step=self.step, members=list(self.group), paths=[x["paths"] for x in rows], out=[])
        )
        if self.backend == "K":
            p, q, m = shape["P"], shape["Q"], shape["m"]
            self.rounds.append(
                dict(
                    step=self.step,
                    shape=shape,
                    inherited=0,
                    dropped=0,
                    second=0,
                    release=0,
                    read=shape["reuse"],
                    write=0,
                    gather=shape["reuse"],
                    zero=m * p,
                    cat=m * (p + q) if p else 0,
                    peak=shape["reuse"] + m * p + m * (p + q),
                )
            )

    def settle(self, i, output, end):
        x = self.pending.pop(i)
        # Keep exactly those rows whose lineages are prefixes of the next confirmed KV.
        history = x["context"]
        confirmed = history + output[:-1]
        submitted = history + output
        lineages = [history[: j + 1] for j in range(x["c"], len(history))]
        lineages.extend(history + p for p in x["paths"])
        keep = [lineages.index(confirmed[:j]) for j in range(x["c"] + 1, len(confirmed) + 1)]
        drop = [j for j in range(len(lineages)) if j not in keep]
        tail = [j for j in drop if lineages[j] == submitted]
        require(not tail or end, (self.case, self.step, i, "stopped on nonterminal hit"))
        version = x["version"] + 1
        self.live[i] = version, len(confirmed)
        r = self.rounds[-1]
        r["inherited"] += len(output) - 1
        r["dropped"] += len(drop)
        r["second"] += int(len(output) > 1 and x["paths"].index(output[:1]) == 1)
        r["write"] += len(confirmed) - x["c"]
        r["peak"] += len(confirmed)
        return dict(
            before=x["c"],
            after=len(confirmed),
            version=version,
            keep=keep,
            drop=drop,
            terminal=end,
            terminal_drop=tail,
        )

    def take(self, kind, i=None, branch=None, work=False, **kw):
        if kind == "scenario":
            kw["kv"] = dict(backend=self.backend, lam=self.lam, bump=self.bump)
        elif kind == "commit":
            out = tokens("".join(kw["tokens"]))
            self.path_rows[-1]["out"].append(out)
            if self.backend == "K":
                terminal = (
                    i in self.gaps or out[-1] == 0 or len(kw["prefix"]) == self.people[i]["limit"]
                )
                kw["kv"] = self.settle(i, out, terminal)
        elif kind == "stop" and self.backend == "K":
            version, count = self.live.pop(i, (0, 0))
            kw["kv"] = dict(version=version, release=count)
            if count:
                self.rounds[-1]["release"] += count
            if i in self.pending:
                x = self.pending.pop(i)
                kw["kv"]["abort"] = len(x["context"]) - x["c"] + len(x["paths"])
        elif kind == "end":
            require(
                not self.pending and not self.live and self.bumped == bool(self.bump), "cache drain"
            )
        return super().take(kind, i, branch, work, **kw)


def replay(raw):
    """Both event and registration journals are required. Inputs here are public observations."""
    try:
        require(set(raw) == {"events", "registrations", "plan"} and raw["plan"] is None, "raw fields")
        regs = [
            dict(t_us=e["t_us"], stage=e["stage"], work_id=e["work_id"])
            for e in raw["events"]
            if e["event"] == "create"
        ]
        require(encode(regs) == encode(raw["registrations"]), "registrations")
        reader = EventReader(raw["events"])
        reader.ledger = {}
        result = reader.run()
        return dict(result, ledger=reader.rounds, plan=reader.path_rows)
    except (KeyError, TypeError, IndexError, AttributeError, StopIteration, ZeroDivisionError) as exc:
        raise ValueError("malformed E025 event stream") from exc
