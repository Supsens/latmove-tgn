"""An explicit execution boundary for this project's cloud-only experiments."""
import os
import platform


def require_cloud():
    approved = (os.environ.get('STAR_TGN_CLOUD') == '1'
                or 'COLAB_RELEASE_TAG' in os.environ
                or 'KAGGLE_KERNEL_RUN_TYPE' in os.environ)
    if platform.system() != 'Linux' or not approved:
        raise RuntimeError('Training and experiment preprocessing require an approved Linux cloud runtime; no laptop training.')
