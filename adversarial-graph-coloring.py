#!/usr/bin/env python3
"""
adversarial-graph-coloring.py

Generates random graph-coloring instances as CNF formulas in DIMACS format.

The encoding uses three constraint families:
  1. At-least-one (ALO): each node must receive at least one color.
  2. At-most-one (AMO):  each node receives at most one color.
                         Uses Sinz's sequential-counter encoding.
  3. Edge constraints:   adjacent nodes must receive different colors.

Adversarial AMO ordering
------------------------
Before invoking the sequential-counter encoder for a node v the color
literals are *reordered* with a permutation pi_v chosen greedily so that
pi_v differs (maximised Kendall-tau distance) from the permutations
already assigned to v's neighbours.  This disrupts the register-propagation
pattern that a CDCL solver can exploit when one node's AMO implications
cascade into an adjacent node's AMO, making instances measurably harder.

Graph generation
----------------
SAT  - planted k-coloring: nodes are pre-assigned random colors; edges
       are drawn only between *differently*-colored nodes at a density
       tuned to the empirical hard region near the k-coloring phase
       transition.
UNSAT - a (k+1)-clique is embedded (guaranteeing chromatic number ≥ k+1)
        and additional random edges are added at the same near-critical
        density.

Usage
-----
    python3 adversarial-graph-coloring.py <n> <k> <SAT|UNSAT> <cnf_file>
                                          [--seed SEED]
                                          [--amo-ordering {adversarial,default}]
                                          [--sat-unsat-density-kminus1-clique]
"""

import argparse
import itertools
import math
import random
import sys
from typing import Dict, List, Set, Tuple


# ─────────────────────────────── utilities ───────────────────────────────────

def kendall_tau_distance(p1: List[int], p2: List[int]) -> int:
    """Number of pairwise inversions between two permutations of the same set."""
    rank = {v: i for i, v in enumerate(p2)}
    seq  = [rank[v] for v in p1]
    k    = len(seq)
    return sum(1 for i in range(k) for j in range(i + 1, k) if seq[i] > seq[j])


# ──────────────────────────── AMO encoding ───────────────────────────────────

def amo_sequential_counter(
    literals: List[int], next_var: int
) -> Tuple[List[List[int]], int]:
    """
    Sinz sequential-counter AMO encoding.

    For n literals  x_1 … x_n  introduces n-1 auxiliary register variables
    s_1 … s_{n-1} and emits the clauses:

        (¬x_1  ∨ s_1)
        for i in 2 … n-1:
            (¬x_i  ∨ s_i)
            (¬s_{i-1} ∨ s_i)
            (¬x_i  ∨ ¬s_{i-1})
        (¬x_n  ∨ ¬s_{n-1})

    Correctness sketch: s_i encodes "at least one of x_1 … x_i is TRUE".
    The clause (¬x_i ∨ ¬s_{i-1}) fires if the register is already set
    (some earlier literal was TRUE) and x_i would also be TRUE — a
    contradiction, enforcing at-most-one.

    Returns (new_clauses, updated_next_var).
    """
    n = len(literals)
    if n <= 1:
        return [], next_var
    if n == 2:
        return [[-literals[0], -literals[1]]], next_var

    clauses: List[List[int]] = []
    s = list(range(next_var, next_var + n - 1))   # s[0] … s[n-2]
    next_var += n - 1

    # first literal
    clauses.append([-literals[0], s[0]])

    # middle literals  (i = 1 … n-2 in 0-based)
    for i in range(1, n - 1):
        clauses.append([-literals[i],  s[i]])
        clauses.append([-s[i - 1],     s[i]])
        clauses.append([-literals[i], -s[i - 1]])

    # last literal
    clauses.append([-literals[-1], -s[-1]])

    return clauses, next_var


# ─────────────────── adversarial permutation assignment ──────────────────────

def _build_candidates(k: int, rng: random.Random) -> List[List[int]]:
    """Return a set of candidate permutations for k colors."""
    base = list(range(k))
    if k <= 6:
        # All k! permutations — feasible up to 720 candidates
        return [list(p) for p in itertools.permutations(base)]

    # For larger k use rotations, reversals, and random samples
    seen: Set[Tuple[int, ...]] = set()
    cands: List[List[int]] = []
    for rot in range(k):
        fwd = tuple((rot + c) % k for c in range(k))
        rev = tuple((rot + c) % k for c in range(k - 1, -1, -1))
        for t in (fwd, rev):
            if t not in seen:
                cands.append(list(t))
                seen.add(t)
    # Top up with random permutations
    attempts = 0
    while len(cands) < 100 and attempts < 10_000:
        p = base[:]
        rng.shuffle(p)
        t = tuple(p)
        if t not in seen:
            cands.append(p)
            seen.add(t)
        attempts += 1
    return cands


def assign_adversarial_permutations(
    n: int, k: int, adj: Dict[int, List[int]], seed: int
) -> Dict[int, List[int]]:
    """
    Greedy adversarial permutation assignment (DSATUR-style).

    Nodes are processed in decreasing-degree order.  For each node v we
    choose the permutation from the candidate set that:

      1. Is not already used by any already-assigned neighbour of v
         (ensuring adjacent nodes have *different* orderings).
      2. Among those, maximises the total Kendall-tau distance to all
         already-assigned neighbour permutations (maximising adversarial
         "spread" across the graph).

    The combined effect: when the sequential-counter register for color c
    at node u propagates, it hits a structurally different register at the
    adjacent node v, lengthening derivations and increasing CDCL difficulty.
    """
    rng       = random.Random(seed)
    base      = list(range(k))
    candidates = _build_candidates(k, rng)

    node_perms: Dict[int, List[int]] = {}

    # Process highest-degree nodes first so their choice constrains neighbours
    order = sorted(range(n), key=lambda v: -len(adj[v]))

    for v in order:
        assigned = [node_perms[u] for u in adj[v] if u in node_perms]
        used_set = {tuple(p) for p in assigned}

        # Prefer permutations not already used by an assigned neighbour
        pool = [c for c in candidates if tuple(c) not in used_set] or candidates

        if not assigned:
            # Unconstrained — use a node-specific random permutation for variety
            p = base[:]
            rng.shuffle(p)
            node_perms[v] = p
        else:
            # Maximise total Kendall-tau distance to assigned neighbours
            node_perms[v] = max(
                pool,
                key=lambda c: sum(kendall_tau_distance(c, q) for q in assigned),
            )

    return node_perms


# ───────────────────────────── graph generation ──────────────────────────────

def _sat_edge_prob(k: int, n: int, sat_density: float) -> float:
    """
    Convert a sat_density fraction (0..1) into an edge probability p_out.

    sat_density = 1.0 means every inter-color edge is present (complete
    k-partite / Turán graph, unique coloring up to permutation).
    sat_density = 0.0 means no edges.

    The maximum number of inter-color edges for a balanced k-partition is
        n² × (k−1) / (2k)
    so sat_density directly controls what fraction of that maximum is used.
    """
    max_inter = (n * n * (k - 1)) / (2.0 * k)
    target_edges = sat_density * max_inter
    num_pairs = n * (n - 1) / 2.0
    # Each pair (u,v) with different colors has probability (k-1)/k of being
    # inter-color, so the raw p_out that achieves target_edges on average is:
    p_out = target_edges / max(num_pairs * (k - 1) / k, 1.0)
    return min(p_out, 0.999)


def generate_sat_graph(
    n: int, k: int, rng: random.Random, sat_density: float = 0.3
) -> Set[Tuple[int, int]]:
    """
    Hard planted k-colorable graph.

    Uses a *balanced* planted coloring (each color class has exactly
    ⌊n/k⌋ or ⌈n/k⌉ nodes, randomly shuffled) so that:
      - All k color classes are equal-sized, hiding the partition structure.
      - Edge density can be pushed high without accidentally making the
        graph UNSAT (no intra-class edges are ever added).

    sat_density controls how much of the maximum possible inter-color edge
    density is used:
      ~0.05  →  sparse, many valid colorings, easy for CDCL
      ~0.25  →  moderate; few valid colorings, moderately hard
      ~0.50  →  dense; planted coloring nearly unique, hard
      ~0.80+ →  very dense; near-complete k-partite, very hard

    At high density the planted coloring is essentially the ONLY valid
    k-coloring (up to permutation of color names), so the solver must
    discover it without the aid of symmetry-breaking or backbone reasoning.
    """
    # Balanced assignment: exactly ⌊n/k⌋ or ⌈n/k⌉ nodes per color class.
    base = list(range(k)) * (n // k) + list(range(n % k))
    rng.shuffle(base)
    planted = base

    p = _sat_edge_prob(k, n, sat_density)

    edges: Set[Tuple[int, int]] = set()
    for u in range(n):
        for v in range(u + 1, n):
            if planted[u] != planted[v] and rng.random() < p:
                edges.add((u, v))
    return edges


def _unsat_edge_prob(k: int, n: int) -> float:
    """Edge probability used by UNSAT generation."""
    target = _TARGET_DEGREE.get(k, k * math.log(k))
    return min(target / max(n - 1, 1), 0.98)


def generate_sat_graph_unsat_density_kminus1_clique(
    n: int, k: int, rng: random.Random
) -> Set[Tuple[int, int]]:
    """
    SAT generator variant:
      - Uses the same edge probability as UNSAT mode.
      - Embeds a (k-1)-clique on nodes with distinct planted colors.

    The graph remains SAT because all edges are still restricted to
    inter-color pairs of a planted k-coloring.
    """
    # Balanced planted coloring
    base = list(range(k)) * (n // k) + list(range(n % k))
    rng.shuffle(base)
    planted = base

    edges: Set[Tuple[int, int]] = set()

    # Build buckets by planted color
    by_color: Dict[int, List[int]] = {c: [] for c in range(k)}
    for v, c in enumerate(planted):
        by_color[c].append(v)

    available_colors = [c for c in range(k) if by_color[c]]
    clique_size = min(max(k - 1, 0), len(available_colors), n)

    if clique_size < k - 1:
        print(
            f"Warning: n={n}, k={k}. Could only embed a {clique_size}-clique "
            f"(requested {k-1}).",
            file=sys.stderr,
        )

    if clique_size >= 2:
        chosen_colors = rng.sample(available_colors, clique_size)
        clique_nodes = [rng.choice(by_color[c]) for c in chosen_colors]
        for i in range(clique_size):
            for j in range(i + 1, clique_size):
                u, v = sorted((clique_nodes[i], clique_nodes[j]))
                edges.add((u, v))

    # Add random inter-color edges at UNSAT density
    p = _unsat_edge_prob(k, n)
    for u in range(n):
        for v in range(u + 1, n):
            if (u, v) not in edges and planted[u] != planted[v] and rng.random() < p:
                edges.add((u, v))
    return edges


def generate_unsat_graph(n: int, k: int, rng: random.Random) -> Set[Tuple[int, int]]:
    """
    Graph with chromatic number ≥ k+1.

    A (k+1)-clique is embedded on randomly chosen nodes (guaranteeing the
    graph is not k-colorable regardless of additional edges), then random
    edges are added at near-critical density to increase solving difficulty.
    """
    if n < k + 1:
        print(
            f"Warning: n={n} ≤ k={k}.  Cannot embed a ({k+1})-clique; "
            f"instance may be SAT.",
            file=sys.stderr,
        )

    edges: Set[Tuple[int, int]] = set()

    # Embed a (k+1)-clique on randomly selected nodes
    clique = rng.sample(range(n), min(k + 1, n))
    for i in range(len(clique)):
        for j in range(i + 1, len(clique)):
            u, v = min(clique[i], clique[j]), max(clique[i], clique[j])
            edges.add((u, v))

    # Additional random edges at near-threshold density
    p = _unsat_edge_prob(k, n)
    for u in range(n):
        for v in range(u + 1, n):
            if (u, v) not in edges and rng.random() < p:
                edges.add((u, v))
    return edges


# ───────────────────────────── CNF assembly ──────────────────────────────────

# Fallback UNSAT density table (kept here so generate_unsat_graph can use it)
_TARGET_DEGREE: Dict[int, float] = {3: 4.2, 4: 6.0, 5: 8.5}


def build_cnf(
    n: int, k: int, sat: bool, seed: int, amo_ordering: str,
    sat_density: float = 0.3,
    sat_unsat_density_kminus1_clique: bool = False,
) -> Tuple[List[List[int]], int, Set[Tuple[int, int]]]:
    """
    Assemble the full graph-coloring CNF.

    Variable layout
    ───────────────
      Primary   x_{v,c}  =  v*k + c + 1   for v ∈ [0,n), c ∈ [0,k)
      Auxiliary          ≥  n*k + 1        (sequential-counter registers)

    sat_density (0..1) controls inter-color edge density for SAT instances;
    see generate_sat_graph for the full description.

    Returns (clauses, total_variable_count, edge_set).
    """
    rng   = random.Random(seed)
    if sat:
        if sat_unsat_density_kminus1_clique:
            edges = generate_sat_graph_unsat_density_kminus1_clique(n, k, rng)
        else:
            edges = generate_sat_graph(n, k, rng, sat_density)
    else:
        edges = generate_unsat_graph(n, k, rng)

    adj: Dict[int, List[int]] = {v: [] for v in range(n)}
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)

    def var(node: int, color: int) -> int:
        return node * k + color + 1

    next_aux = n * k + 1
    if amo_ordering == "adversarial":
        perms = assign_adversarial_permutations(n, k, adj, seed + 1)
    else:
        # Default ordering: x_{v,0}, x_{v,1}, ..., x_{v,k-1} for every node.
        perms = {v: list(range(k)) for v in range(n)}

    clauses: List[List[int]] = []

    # ── ALO: each node has at least one color ─────────────────────────────
    for v in range(n):
        clauses.append([var(v, c) for c in range(k)])

    # ── AMO: each node has at most one color (selected ordering) ───────────
    for v in range(n):
        pi   = perms[v]
        lits = [var(v, pi[i]) for i in range(k)]
        new_clauses, next_aux = amo_sequential_counter(lits, next_aux)
        clauses.extend(new_clauses)

    # ── Edge constraints: adjacent nodes share no color ───────────────────
    for u, v in sorted(edges):
        for c in range(k):
            clauses.append([-var(u, c), -var(v, c)])

    return clauses, next_aux - 1, edges


# ───────────────────────────── DIMACS writer ─────────────────────────────────

def write_dimacs(
    path: str,
    clauses: List[List[int]],
    num_vars: int,
    comments: List[str] = None,
) -> None:
    with open(path, "w") as f:
        for line in (comments or []):
            f.write(f"c {line}\n")
        f.write(f"p cnf {num_vars} {len(clauses)}\n")
        for clause in clauses:
            f.write(" ".join(map(str, clause)) + " 0\n")


# ───────────────────────────────── CLI ───────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("n",               type=int,
                        help="Number of nodes in the graph")
    parser.add_argument("k",               type=int,
                        help="Number of colors")
    parser.add_argument("satisfiability",  choices=["SAT", "UNSAT"],
                        help="SAT = k-colorable planted graph; "
                             "UNSAT = graph containing a (k+1)-clique")
    parser.add_argument("cnf_filename",
                        help="Output file (DIMACS CNF format)")
    parser.add_argument("--seed",          type=int, default=42,
                        help="Random seed (default: 42)")
    parser.add_argument(
        "--amo-ordering",
        choices=["adversarial", "default"],
        default="adversarial",
        help="AMO literal ordering: adversarial (default) or default",
    )
    parser.add_argument(
        "--sat-density",
        type=float,
        default=0.3,
        metavar="D",
        help=(
            "For SAT instances: fraction of the maximum possible inter-color "
            "edges to include (0..1, default 0.3).  Higher values produce "
            "denser graphs with fewer valid colorings and harder CDCL search.  "
            "Rough guide: 0.05=easy, 0.25=moderate, 0.50=hard, 0.80=very hard."
        ),
    )
    parser.add_argument(
        "--sat-unsat-density-kminus1-clique",
        action="store_true",
        help=(
            "SAT-only mode: use the same edge probability as UNSAT generation "
            "and embed a (k-1)-clique while preserving planted k-colorability."
        ),
    )
    args = parser.parse_args()

    if args.n < 1:
        sys.exit("Error: n must be ≥ 1")
    if args.k < 2:
        sys.exit("Error: k must be ≥ 2")
    if not (0.0 < args.sat_density <= 1.0):
        sys.exit("Error: --sat-density must be in (0, 1]")

    sat     = args.satisfiability == "SAT"
    clauses, num_vars, edges = build_cnf(
        args.n,
        args.k,
        sat,
        args.seed,
        args.amo_ordering,
        args.sat_density,
        args.sat_unsat_density_kminus1_clique,
    )

    amo_desc = (
        "sequential-counter AMO (adversarial ordering)"
        if args.amo_ordering == "adversarial"
        else "sequential-counter AMO (default ordering)"
    )

    if args.satisfiability == "SAT":
        if args.sat_unsat_density_kminus1_clique:
            density_note = "  sat_mode=unsat_density_kminus1_clique"
        else:
            density_note = f"  sat_density={args.sat_density}"
    else:
        density_note = ""
    comments = [
        "Adversarial graph-coloring CNF",
        f"n={args.n}  k={args.k}  type={args.satisfiability}  seed={args.seed}{density_note}",
        f"edges={len(edges)}  vars={num_vars}  clauses={len(clauses)}",
        f"Encoding: ALO + {amo_desc} + edge constraints",
    ]
    write_dimacs(args.cnf_filename, clauses, num_vars, comments)

    print(
        f"Generated {args.satisfiability}: n={args.n} k={args.k} "
        f"edges={len(edges)} vars={num_vars} clauses={len(clauses)} "
        f"amo_ordering={args.amo_ordering} -> {args.cnf_filename}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
