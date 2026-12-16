import time

from services.legal_research.lhc_judgments import (
    download_lhc_judgments_batch,
)

BATCH_SIZE = 5
MAX_BATCHES = 140
DELAY_SECONDS = 2


def main():
    totals = {
        "downloaded": 0,
        "duplicates": 0,
        "failed": 0,
    }

    for batch_number in range(1, MAX_BATCHES + 1):
        print(f"\n--- LHC BATCH {batch_number}/{MAX_BATCHES} ---")

        result = download_lhc_judgments_batch(limit=BATCH_SIZE)

        for key in totals:
            totals[key] += result[key]

        print("BATCH RESULT:", result)
        print("CUMULATIVE TOTALS:", totals)

        if result["selected"] == 0:
            print("\nNo more pending LHC judgments.")
            break

        if batch_number < MAX_BATCHES:
            time.sleep(DELAY_SECONDS)

    print("\n========== FINAL LHC DOWNLOAD SUMMARY ==========")
    print(totals)


if __name__ == "__main__":
    main()
