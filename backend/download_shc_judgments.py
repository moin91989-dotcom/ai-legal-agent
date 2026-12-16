import time
from services.legal_research.shc_judgments import download_shc_judgments_batch

BATCH_SIZE = 25
MAX_BATCHES = 120

total_downloaded = 0
total_failed = 0
total_duplicates = 0

print("SHC AUTOMATIC JUDGMENT DOWNLOADER STARTED")

try:
    for batch_number in range(1, MAX_BATCHES + 1):
        print(f"\n{'=' * 45}")
        print(f"BATCH {batch_number}/{MAX_BATCHES}")
        print(f"{'=' * 45}")

        result = download_shc_judgments_batch(limit=BATCH_SIZE)

        total_downloaded += result["downloaded"]
        total_failed += result["failed"]
        total_duplicates += result["duplicates"]

        print("\nBATCH SUMMARY")
        print(f"Selected: {result['selected']}")
        print(f"Downloaded: {result['downloaded']}")
        print(f"Failed: {result['failed']}")
        print(f"Duplicates: {result['duplicates']}")

        print("\nCUMULATIVE SUMMARY")
        print(f"Downloaded: {total_downloaded}")
        print(f"Failed: {total_failed}")
        print(f"Duplicates: {total_duplicates}")

        if result["selected"] == 0:
            print("\nNo pending judgments remain.")
            break

        time.sleep(2)

except KeyboardInterrupt:
    print("\nStopped manually. Previously committed records remain saved.")

except Exception as exc:
    print(f"\nDownloader stopped due to error: {exc}")

finally:
    print("\nFINAL SESSION SUMMARY")
    print(f"Downloaded: {total_downloaded}")
    print(f"Failed: {total_failed}")
    print(f"Duplicates: {total_duplicates}")
