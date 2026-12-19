# SUPPLEMENTARY, NON-STANDARD mapper classes (not part of URBANopt).
#
# URBANopt's standard Baseline mapper (mappers/Baseline.rb, lookup_building_type)
#   - maps every 'Food service' building to the FullServiceRestaurant prototype
#     (URBANopt has no quick-service restaurant building type), and
#   - maps 'Lodging' with more than 3 stories to LargeHotel.
# UBEM-MCP modelled three buildings as quick_service_restaurant and the 4-story hotel
# as small_hotel. These two subclasses change ONLY the prototype name passed to
# openstudio-standards, so that those four buildings can also be simulated with the
# same DOE prototype family that UBEM-MCP used. Everything else is inherited from the
# unmodified BaselineMapper.
#
# They are used only in the supplementary scenario prototype_variant_scenario.csv;
# the main results (urbanopt_campus_results.csv) use the unmodified BaselineMapper.

require_relative 'Baseline'

module URBANopt
  module Scenario
    class BaselineSmallHotelMapper < BaselineMapper
      def lookup_building_type(building_type, template, footprint_area, number_of_stories)
        return 'SmallHotel' if building_type == 'Lodging'

        super
      end
    end

    class BaselineQuickServiceRestaurantMapper < BaselineMapper
      def lookup_building_type(building_type, template, footprint_area, number_of_stories)
        return 'QuickServiceRestaurant' if building_type == 'Food service'

        super
      end
    end
  end
end
