# URBANopt CLI on top of the official NREL OpenStudio image.
#
# Version pairing follows the URBANopt compatibility matrix
# (https://docs.urbanopt.net/developer_resources/compatibility_matrix.html):
#   URBANopt CLI 1.1.0 - 1.3.0  <->  OpenStudio 3.10.0, Ruby 3.2.2
# and the "manual install" route of https://docs.urbanopt.net/installation/linux.html
# (Ruby 3.2.2, Bundler 2.4.10, OpenStudio 3.10.0, RUBYLIB -> OpenStudio Ruby dir,
#  then `gem install urbanopt-cli`).
#
# nrel/openstudio:3.10.0 already provides Ruby 3.2.2, Bundler 2.4.10,
# OpenStudio 3.10.0 (EnergyPlus 25.1.0) and RUBYLIB=/usr/local/openstudio-3.10.0/Ruby.
FROM nrel/openstudio:3.10.0

# URBANopt CLI 1.3.0 (latest stable release at the time of this work) from rubygems.org
RUN gem install urbanopt-cli -v 1.3.0 --no-document

# python3 (already in the base image) is only used by the small helper scripts
# in this folder (make_feature_file.py, collect_results.py); no extra packages.

WORKDIR /uo
CMD ["bash"]
