#!/usr/bin/env python3
# Minimal imports in first place
import os
import sys
import logging
logger = logging.getLogger(__name__)

if sys.version_info < (3, 11):
    logger.error("Python 3.11+ is needed, sorry.")
    sys.exit(1)

import argparse

def main():
    logger.warning("This stub does nothing yet.")

if __name__ == "__main__":
    main()
