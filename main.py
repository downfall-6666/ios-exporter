import os

import subprocess

import time

import sys

import sqlite3

import shutil

GLOBAL_IDEVICEBACKUP2_DIR = "ios_backup_dir"
HEIC_TESTING_DIR = "heic_testing_folder"

class iPhoneCtl:

    def __init__(self):

        self.found_apple_idevice_ids = None

        self.MANIFEST_DB_PATH = ""

        self.try_ffmpeg_media_list = []

        self.ffmpeg_decode_error_list = []

        self.verify_media_dict_with_type = {}

        self.rsync_heic_media_list = []

        self.rsync_regular_media_list = []

        self.heif_convert_failed_list = []

        self.file_count = 0

    def create_idevice_backup_dest(self):
        os.makedirs(HEIC_TESTING_DIR, exist_ok=True)

        if os.path.exists(GLOBAL_IDEVICEBACKUP2_DIR):

            print(f"{GLOBAL_IDEVICEBACKUP2_DIR} already exists. NOT creating.")

        else:

            try:

                os.mkdir(GLOBAL_IDEVICEBACKUP2_DIR)

            except PermissionError:

                print("You do not have permission to create folders.\nRun with sudo or change your working dir.")

    def find_apple_devices(self):

        print("Entering function find_apple_devices()")

        print("Script currently supports one device at a time.\nUnplug all other ios devices.")

        self.found_apple_idevice_ids = subprocess.run(["idevice_id -l"],

        shell=True,

        capture_output=True,

        text=True)

        print(f"Found: {self.found_apple_idevice_ids}.") # do not mutate device id object with parser

        if self.found_apple_idevice_ids.returncode != 0:

            print("An error occurred while trying to find apple devices. Please try:\n(1): Using a different cable.\n(2): Using a different port.\n(3): Although obvious, make sure the device is actually on and plugged in.")

        elif self.found_apple_idevice_ids.returncode == 0:

            print(f"Successfully found idevice_id {self.found_apple_idevice_ids}.")

        else:

            print("Unknown error. Debug.")

            sys.exit(1)

    def idevicepair(self, found_apple_idevice_ids):

        print("Entering function idevicepair()")

        print("Device timer is about to initiate. You will have 10 seconds to pair.\nIf it fails, the script will handle the crash and fail gracefully.\nNote: If the device is older, you may not have to enter passcode.")

        print("Attempting to pair idevice...")

        subprocess.run(["idevicepair", "pair", "-u", self.found_apple_idevice_ids.stdout.strip()], capture_output=True, text=True)

        for i in range(1, 5):

            print(f"You have: {i} seconds")

            time.sleep(1)

    def idevicepairvalidate(self):

        print("Entering function idevicepairvalidate()")

        validate_returncode = subprocess.run(["idevicepair validate"], shell=True, capture_output=True, text=True)

        if validate_returncode.returncode != 0:

            print(f"Error occurred. Failed to validate object: {validate_returncode}. It should be 0.")

        elif validate_returncode.returncode == 0:

            print("Success. Attempting to backup now.")

        else:

            print("Unknown error in idevicepairvalidate(). Debug.")

            sys.exit(1)

    def idevicebackup2(self):

        print("Entering function idevicebackup2()")

        backup_result = subprocess.run(["idevicebackup2", "backup", "--full", GLOBAL_IDEVICEBACKUP2_DIR], text=True)

        if backup_result.returncode != 0:

            print("Backup failed. Check permissions, whether the device is in the proper state, and make sure you didn't delete the folder the script created.")

            sys.exit(1)

        elif backup_result.returncode == 0:

            print("Backup succeeded (god willing)")

        else:

            print("Unknown error in idevicebackup2(). Debug.")

            sys.exit(1)

    def find_manifest_db(self):

        print("Entering function find_manifest_db()")

        print("Trying to locate Manifest.db")

        self.MANIFEST_DB_PATH = subprocess.run(["find ios_backup_dir -iname Manifest.db"], shell=True, capture_output=True, text=True).stdout

        #this is hardcoded, fix it/change it

        self.MANIFEST_DB_PATH = self.MANIFEST_DB_PATH.strip()

        print(self.MANIFEST_DB_PATH)

    def translate_sql_to_dict(self):

        print("Entering function translate_sql_to_dict()")

        sqlite_backend = sqlite3.connect(self.MANIFEST_DB_PATH)

        cursor = sqlite_backend.cursor()

        cursor.execute("""

        SELECT fileID, relativePath FROM Files

        WHERE domain = 'CameraRollDomain'

        AND relativePath LIKE 'Media/DCIM/%'

        AND (

        LOWER(relativePath) LIKE '%.heic%'

        OR LOWER(relativePath) LIKE '%.jpg%'

        OR LOWER(relativePath) LIKE '%.png%'

        OR LOWER(relativePath) LIKE '%.mov%'

        OR LOWER(relativePath) LIKE '%.mp4%'

        );

        """)

        all_media = cursor.fetchall()

        i = 0

        for x in all_media:

            file_id = x[0]

            path = x[1]

            file_prefix = file_id[:2]

            idevice = self.found_apple_idevice_ids

            #print(f"File: {file_id} maps to {path}")

            filename, filetype_of_hashed_file = path.rsplit(".", 1)

            path_to_file = os.path.join(GLOBAL_IDEVICEBACKUP2_DIR, idevice.stdout.strip(), file_prefix, file_id)

            print(path_to_file)
            self.file_count += 1

            self.verify_media_dict_with_type[i] = {

            "hashed_path": path_to_file,

            "assumed_filetype": filetype_of_hashed_file

            }

            i += 1

        sqlite_backend.close()

        #implement exif extraction, parsing/location of sidecars, and better assumptions about what to expect based on device version.

    def ffmpeg_found_media(self):

        print("Entering ffmpeg_found_media()")

        os.makedirs("ffmpeg_decode_error_files", exist_ok=True)

        print(f"Attempting ffmpeg of all media. Found media count: {len(self.try_ffmpeg_media_list)}")

        counter = 1

        for i, (key, value) in enumerate(self.verify_media_dict_with_type.items()):

            file = value.get("hashed_path")

            filetype = value.get("assumed_filetype")

            if filetype == "HEIC":
               # print(repr(file))
               
                result = subprocess.run(["heif-convert", file, "heic_output.jpg"], text=True, capture_output=True)
                
                if result.returncode == 0:

                    print(f"{file} of type {filetype} passed heif-convert test. Files done: {counter}")

                    self.rsync_heic_media_list.append(file)

                    counter += 1

                else:

                    print(f"{file} failed during heif convert. Inspect. Files done: {counter}")

                    counter += 1

                    subprocess.run(["rsync", "-avc", "--fsync", "--backup", "--suffix=_dup", file, "heic_convert_error_files/"], capture_output=True, text=True)

                    self.heif_convert_failed_list.append(file)
            else:
            
                ffmpeg_verbose = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", file, "-f", "null", "-"], capture_output=True, text=True)

                if ffmpeg_verbose.returncode != 0:

                    print(ffmpeg_verbose.returncode)

                    print(f"File {file} has an error. Revisit. Verbose output: {ffmpeg_verbose}. Files done: {counter}")

                    counter += 1

                    self.ffmpeg_decode_error_list.append(file)

                    subprocess.run(["rsync", "-avc", "--fsync", "--backup", "--suffix=_dup", file, "ffmpeg_decode_error_files/"], text=True)

                    print(f"Moving {file} to ffmpeg_decode_error_files.")

                else:

                    print(f"{file} of type {filetype} passed ffmpeg test. Files done: {counter}")

                    counter += 1

                    self.rsync_regular_media_list.append(file)

        print(f"All media list parsed. Found: {len(self.ffmpeg_decode_error_list) + len(self.heif_convert_failed_list)} errors.\n Should ideally be zero.\n Total media files: {self.file_count}")

    def save_detected_media(self):
        with open("rsync_list.txt", "w",) as f:
            for item in self.rsync_heic_media_list + self.rsync_regular_media_list:
                f.write(f"{item}\n")
        rsync_command = "rsync -avc --backup --suffix=_dup --files-from=rsync_list.txt . ./rsync_landing_pad"
        os.makedirs("rsync_landing_pad", exist_ok=True)
        result = subprocess.run([rsync_command], shell=True, capture_output=True, text=True)
        #print(result)
        if result.returncode == 0:
            print("Rsync save successful.")
        else:
            print("Rsync save failed.")

    def imessage_export(self):

        pass

    #grab imessage exports after

    def locate_voicemails(self):

        pass

    #Ignore if carrier locked SIM.

    def status_report(self):

        pass

    #just print file count, size, etc. Should match up roughly.

    #keep apple's proprietary sidecar files.

    def run(self):
        self.create_idevice_backup_dest()

        self.find_apple_devices()

        self.idevicepair(self.found_apple_idevice_ids)

        self.idevicepairvalidate()

        self.idevicebackup2()

        self.find_manifest_db()

        self.translate_sql_to_dict()

        self.ffmpeg_found_media()

        self.save_detected_media()

iosctl = iPhoneCtl()

iosctl.run() 

