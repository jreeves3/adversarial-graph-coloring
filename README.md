# adversarial-graph-coloring

`adversarial-graph-coloring.py` generates graph-coloring SAT/UNSAT instances in DIMACS CNF format.
It uses standard graph-coloring constraints (ALO, AMO, edge constraints) and can apply an adversarial AMO literal ordering to make instances harder for CDCL solvers.

## Generate a single instance

Run:

python3 adversarial-graph-coloring.py <n> <k> <SAT|UNSAT> <output.cnf> [--seed SEED] [--amo-ordering {adversarial,default}] [--sat-unsat-density-kminus1-clique]

Arguments:
- `<n>`: number of vertices
- `<k>`: number of colors
- `<SAT|UNSAT>`: choose satisfiable or unsatisfiable instance generation
- `<output.cnf>`: output DIMACS CNF path

Example:

python3 adversarial-graph-coloring.py 200 10 UNSAT adv_gc_n200_k10_UNSAT_s42.cnf --seed 42 --amo-ordering adversarial

## Generate a benchmark batch

Use the benchmark helper script:

sh gen-graph.sh [OUTPUT_DIR]

- If `OUTPUT_DIR` is omitted, files are written to `./cnf_instances/`.
- The benchmark set is defined in the `INSTANCES` array inside `gen-graph.sh`.