import argparse
import asyncio
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

from agentic_baseline.experiments.orchestrator import (
    VARIANT_REGISTRY,
    run_experiment_suite,
)


async def async_main(args: argparse.Namespace) -> None:
    load_dotenv()

    if args.list_variants:
        for name, spec in VARIANT_REGISTRY.items():
            print(f"{name}: {spec.description}")
        return

    result = await run_experiment_suite(
        task=args.task,
        instance_id=args.instance,
        variants=args.variants or list(VARIANT_REGISTRY),
        seed=args.seed,
        num_runs=args.num_runs,
        compare=not args.no_compare,
        golden_dataset_path=args.golden_dataset,
        metric_match_mode=args.metric_match_mode,
    )

    logger.info("Experiment suite completed: {}", result.suite_dir)
    for variant_result in result.variants:
        logger.info(
            "Variant {}: {} succeeded, {} failed",
            variant_result.variant,
            variant_result.succeeded,
            variant_result.failed,
        )
    if result.comparison is not None:
        logger.info(
            "Comparison reports: {} and {}",
            Path(result.suite_dir) / "comparison.json",
            Path(result.suite_dir) / "comparison.md",
        )


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--instance",
        default="default",
        help="Instance identifier for this experiment run — labels which document "
        "set/task variant you're testing (e.g. 'docset-1' or "
        "'ref000-countersyn01'). Defaults to 'default' if you only have one "
        "document set.",
    )

    parser.add_argument(
        "--task",
        default=None,
        help="Task description/objective given to the agent(s). For the "
        "Contradictor benchmark: find counterarguments matching arguments in the "
        "reference text.",
    )

    parser.add_argument(
        "--variants",
        nargs="+",
        default=None,
        help="Variant names to run (defaults to all registry variants when "
        "omitted). Use --list-variants to see names and descriptions. "
        "Valid variants: " + ", ".join(sorted(VARIANT_REGISTRY)),
    )

    parser.add_argument(
        "--num-runs",
        type=int,
        default=3,
        help="Number of runs per variant.",
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Base seed for the suite.",
    )

    parser.add_argument(
        "--golden-dataset",
        type=Path,
        default=None,
        help="Path to the Contradictor golden argument annotations used for "
        "quality metrics. Defaults to "
        "data/golden_dataset/argument-annotations.json.",
    )

    parser.add_argument(
        "--metric-match-mode",
        choices=["exact", "normalized", "fuzzy"],
        default="fuzzy",
        help="How predicted and golden arguments are matched when computing "
        "Contradictor metrics: exact reproduces upstream string equality; "
        "normalized ignores case/whitespace/punctuation; fuzzy (default) "
        "tolerates paraphrasing.",
    )

    parser.add_argument(
        "--no-compare",
        action="store_true",
        default=False,
        help="Skip generating the comparison report across variants.",
    )

    parser.add_argument(
        "--list-variants",
        action="store_true",
        default=False,
        help="Print the registered variant names and exit.",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    valid_variants = sorted(VARIANT_REGISTRY)
    if args.variants is not None:
        invalid = [variant for variant in args.variants if variant not in VARIANT_REGISTRY]
        if invalid:
            parser.error(
                f"Invalid variant(s): {', '.join(invalid)}. "
                f"Valid variants: {', '.join(valid_variants)}"
            )

    if not args.list_variants and args.num_runs < 1:
        parser.error("--num-runs must be >= 1")

    if not args.list_variants and not args.task:
        parser.error("--task is required unless --list-variants is given")

    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
