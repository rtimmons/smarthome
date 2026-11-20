/**
 * Home Assistant Scene Definitions
 *
 * This file defines all scenes in the smart home system.
 * Scenes describe desired states for lights and other devices.
 *
 * TODO: Fill out scenes for remaining rooms using devices.ts as the source of truth
 */

import { SceneRegistry, Scene } from "./types";
import { devices, getPairedDeviceName } from "./devices";

/**
 * Scene Registry
 *
 * Defines all scenes in the system.
 * Each scene specifies the desired state for lights and other devices.
 *
 * Example usage:
 *   scenes.bedroom_high -> { name: "Bedroom - High", lights: [...] }
 *
 * Naming convention:
 *   <room>_<brightness_level> - e.g., bedroom_high, office_medium, kitchen_off
 *   <room>_<activity> - e.g., living_room_movie, bedroom_reading
 */
export const scenes: SceneRegistry = {
  led_grid_wall_ten_percent: {
    name: "LED Grid Wall - Ten Percent",
    fastSceneConvergence: false,
    lights: [{ device: "led_grid_wall", state: "on", brightness: 26 }]
  },

  // ============================================================================
  // Outdoor Scenes (exposed through the dashboard's Move room)
  // ============================================================================

  outdoor_high: {
    name: "Outdoor - High",
    lights: [
      {
        device: "outdoor_cafe",
        state: "on"
      },
      {
        device: "outdoor_sconces",
        state: "on",
        brightness: 255
      }
    ]
  },

  outdoor_medium: {
    name: "Outdoor - Medium",
    lights: [
      {
        device: "outdoor_cafe",
        state: "on"
      },
      {
        device: "outdoor_sconces",
        state: "on",
        brightness: 89
      }
    ]
  },

  outdoor_low: {
    name: "Outdoor - Low",
    lights: [
      {
        device: "outdoor_cafe",
        state: "off"
      },
      {
        device: "outdoor_sconces",
        state: "on",
        brightness: 20
      }
    ]
  },

  outdoor_off: {
    name: "Outdoor - Off",
    lights: [
      {
        device: "outdoor_cafe",
        state: "off"
      },
      {
        device: "outdoor_sconces",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // Office Scenes
  // ============================================================================

  office_high: {
    name: "Office - High",
    lights: [
      {
        device: "office_abovecouch",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "office_abovetv",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "office_sidetable",
        state: "on",
        brightness: 255,
        color_temp_kelvin: 2700
      }
    ],
    switches: {
      office_pianolight: "on"
    }
  },

  office_medium: {
    name: "Office - Medium",
    lights: [
      {
        device: "office_abovecouch",
        state: "on",
        brightness: 89,
        rgbw_color: [0, 0, 0, 89]
      },
      {
        device: "office_abovetv",
        state: "on",
        brightness: 89,
        rgbw_color: [0, 0, 0, 89]
      },
      {
        device: "office_sidetable",
        state: "on",
        brightness: 89,
        color_temp_kelvin: 2700
      }
    ],
    switches: {
      office_pianolight: "off"
    }
  },

  office_low: {
    name: "Office - Low",
    lights: [
      {
        device: "office_sidetable",
        state: "on",
        brightness: 20,
        color_temp_kelvin: 2700
      },
      {
        device: "office_abovecouch",
        state: "off"
      },
      {
        device: "office_abovetv",
        state: "off"
      }
    ],
    switches: {
      office_pianolight: "off"
    }
  },

  office_off: {
    name: "Office - Off",
    lights: [
      {
        device: "office_abovecouch",
        state: "off"
      },
      {
        device: "office_abovetv",
        state: "off"
      },
      {
        device: "office_sidetable",
        state: "off"
      }
    ],
    switches: {
      office_pianolight: "off"
    }
  },

  // ============================================================================
  // Bathroom Scenes
  // ============================================================================

  bathroom_high: {
    name: "Bathroom - High",
    lights: [
      {
        device: "bathroom_vanity_left",
        state: "on",
        brightness: 254,
        color_temp_kelvin: 2700
      },
      {
        device: "bathroom_vanity_right",
        state: "on",
        brightness: 254,
        color_temp_kelvin: 2700
      },
      {
        device: "bathroom_abovesauna",
        state: "on",
        brightness: 254,
        color_temp_kelvin: 2700
      },
      {
        device: "bathroom_edison_top",
        state: "on",
        brightness: 254
      },
      {
        device: "bathroom_edison_bottom",
        state: "on",
        brightness: 254
      }
    ]
  },

  bathroom_medium: {
    name: "Bathroom - Medium",
    lights: [
      {
        device: "bathroom_vanity_left",
        state: "on",
        brightness: 89,
        color_temp_kelvin: 2700
      },
      {
        device: "bathroom_vanity_right",
        state: "on",
        brightness: 89,
        color_temp_kelvin: 2700
      },
      {
        device: "bathroom_abovesauna",
        state: "off"
      },
      {
        device: "bathroom_edison_top",
        state: "on",
        brightness: 89
      },
      {
        device: "bathroom_edison_bottom",
        state: "on",
        brightness: 89
      }
    ]
  },

  bathroom_low: {
    name: "Bathroom - Low",
    lights: [
      {
        device: "bathroom_vanity_left",
        state: "off"
      },
      {
        device: "bathroom_vanity_right",
        state: "off"
      },
      {
        device: "bathroom_abovesauna",
        state: "off"
      },
      {
        device: "bathroom_edison_top",
        state: "off"
      },
      {
        device: "bathroom_edison_bottom",
        state: "on",
        brightness: 20
      }
    ]
  },

  bathroom_off: {
    name: "Bathroom - Off",
    lights: [
      {
        device: "bathroom_vanity_left",
        state: "off"
      },
      {
        device: "bathroom_vanity_right",
        state: "off"
      },
      {
        device: "bathroom_abovesauna",
        state: "off"
      },
      {
        device: "bathroom_edison_top",
        state: "off"
      },
      {
        device: "bathroom_edison_bottom",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // Guest Bathroom Scenes
  // ============================================================================

  guest_bathroom_high: {
    name: "Guest Bathroom - High",
    lights: [
      {
        device: "guestbathroom_overhead",
        state: "on",
        brightness: 255
      },
      {
        device: "guestbathroom_sconce",
        state: "on",
        brightness: 255
      }
    ]
  },

  guest_bathroom_medium: {
    name: "Guest Bathroom - Medium",
    lights: [
      {
        device: "guestbathroom_overhead",
        state: "on",
        brightness: 89
      },
      {
        device: "guestbathroom_sconce",
        state: "on",
        brightness: 89
      }
    ]
  },

  guest_bathroom_low: {
    name: "Guest Bathroom - Low",
    lights: [
      {
        device: "guestbathroom_overhead",
        state: "off"
      },
      {
        device: "guestbathroom_sconce",
        state: "on",
        brightness: 20
      }
    ]
  },

  guest_bathroom_off: {
    name: "Guest Bathroom - Off",
    lights: [
      {
        device: "guestbathroom_overhead",
        state: "off"
      },
      {
        device: "guestbathroom_sconce",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // Closet Scenes
  // Keep the existing preset IDs for dashboard, webhook, and voice callers.
  // The closet relay has one on level.
  // ============================================================================

  closet_high: {
    name: "Closet - High",
    lights: [
      {
        device: "closet_main",
        state: "on"
      }
    ]
  },

  closet_medium: {
    name: "Closet - Medium",
    lights: [
      {
        device: "closet_main",
        state: "on"
      }
    ]
  },

  closet_low: {
    name: "Closet - Low",
    lights: [
      {
        device: "closet_main",
        state: "on"
      }
    ]
  },

  closet_off: {
    name: "Closet - Off",
    lights: [
      {
        device: "closet_main",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // Living Room Scenes
  // ============================================================================

  living_room_high: {
    name: "Living Room - High",
    lights: [
      {
        device: "led_grid_wall",
        state: "on",
        brightness: 255
      },
      {
        device: "living_floor",
        state: "on",
        brightness: 255,
        color_temp_kelvin: 2700
      },
      {
        device: "entry_nook",
        state: "on",
        brightness: 255,
        color_temp_kelvin: 2700
      },
      {
        device: "living_curtains",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "living_windowsillleft",
        state: "on",
        brightness: 180,
        rgbw_color: [0, 0, 0, 180]
      },
      {
        device: "living_windowsillright",
        state: "on",
        brightness: 180,
        rgbw_color: [0, 0, 0, 180]
      },
      {
        device: "living_behindtv",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "living_desklamps",
        state: "on",
        brightness: 255
      },
      {
        device: "living_sliderring",
        state: "on",
        brightness: 255
      },
      {
        device: "living_abovetv",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "living_cornerspot",
        state: "on",
        brightness: 255
      },
      {
        device: "living_hallway",
        state: "on",
        brightness: 255
      }
    ],
    switches: {
      living_ledwall: "on",
      living_sillleftpower: "on"
    }
  },

  living_room_medium: {
    name: "Living Room - Medium",
    lights: [
      {
        device: "led_grid_wall",
        state: "on",
        brightness: 128
      },
      {
        device: "living_floor",
        state: "on",
        brightness: 38,
        color_temp_kelvin: 2700
      },
      {
        device: "entry_nook",
        state: "on",
        brightness: 26,
        color_temp_kelvin: 2700
      },
      {
        device: "living_curtains",
        state: "off"
      },
      {
        device: "living_windowsillleft",
        state: "off"
      },
      {
        device: "living_windowsillright",
        state: "off"
      },
      {
        device: "living_behindtv",
        state: "on",
        brightness: 51,
        rgbw_color: [0, 0, 0, 51]
      },
      {
        device: "living_desklamps",
        state: "off"
      },
      {
        device: "living_sliderring",
        state: "off"
      },
      {
        device: "living_abovetv",
        state: "on",
        brightness: 51,
        rgbw_color: [0, 0, 0, 51]
      },
      {
        device: "dining_abovetable",
        state: "off"
      },
      {
        device: "kitchen_dining_nook",
        state: "off"
      },
      {
        device: "kitchen_hanging",
        state: "off"
      },
      {
        device: "living_cornerspot",
        state: "off"
      },
      {
        device: "living_hallway",
        state: "off"
      }
    ],
    switches: {
      living_sillleftpower: "off"
    }
  },

  living_room_low: {
    name: "Living Room - Low",
    lights: [
      {
        device: "led_grid_wall",
        state: "on",
        brightness: 26
      },
      {
        device: "living_floor",
        state: "on",
        brightness: 13,
        color_temp_kelvin: 2700
      },
      {
        device: "entry_nook",
        state: "on",
        brightness: 13,
        color_temp_kelvin: 2700
      },
      {
        device: "living_curtains",
        state: "off"
      },
      {
        device: "living_windowsillleft",
        state: "off"
      },
      {
        device: "living_windowsillright",
        state: "off"
      },
      {
        device: "living_behindtv",
        state: "off"
      },
      {
        device: "living_desklamps",
        state: "off"
      },
      {
        device: "living_sliderring",
        state: "off"
      },
      {
        device: "living_abovetv",
        state: "off"
      },
      {
        device: "living_cornerspot",
        state: "off"
      },
      {
        device: "living_hallway",
        state: "off"
      }
    ],
    switches: {
      living_sillleftpower: "off"
    }
  },

  living_room_off: {
    name: "Living Room - Off",
    lights: [
      { device: "led_grid_wall", state: "off" },
      {
        device: "living_floor",
        state: "off"
      },
      {
        device: "entry_nook",
        state: "off"
      },
      {
        device: "living_curtains",
        state: "off"
      },
      {
        device: "living_windowsillleft",
        state: "off"
      },
      {
        device: "living_windowsillright",
        state: "off"
      },
      {
        device: "living_behindtv",
        state: "off"
      },
      {
        device: "living_desklamps",
        state: "off"
      },
      {
        device: "living_sliderring",
        state: "off"
      },
      {
        device: "living_abovetv",
        state: "off"
      },
      {
        device: "living_cornerspot",
        state: "off"
      },
      {
        device: "living_hallway",
        state: "off"
      }
    ],
    switches: {
      living_sillleftpower: "off"
    }
  },

  // ============================================================================
  // Maker Room Scenes
  // ============================================================================

  makerroom_high: {
    name: "Maker Room - High",
    lights: [
      {
        device: "makerroom_main",
        state: "on",
        brightness: 255
      },
      {
        device: "makerroom_undershelf",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      }
    ]
  },

  makerroom_medium: {
    name: "Maker Room - Medium",
    lights: [
      {
        device: "makerroom_main",
        state: "on",
        brightness: 89
      },
      {
        device: "makerroom_undershelf",
        state: "on",
        brightness: 89,
        rgbw_color: [0, 0, 0, 89]
      }
    ]
  },

  makerroom_low: {
    name: "Maker Room - Low",
    lights: [
      {
        device: "makerroom_main",
        state: "off"
      },
      {
        device: "makerroom_undershelf",
        state: "on",
        brightness: 20,
        rgbw_color: [0, 0, 0, 20]
      }
    ]
  },

  makerroom_off: {
    name: "Maker Room - Off",
    lights: [
      {
        device: "makerroom_main",
        state: "off"
      },
      {
        device: "makerroom_undershelf",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // Kitchen Scenes (includes dining area)
  // ============================================================================

  kitchen_high: {
    name: "Kitchen - High",
    lights: [
      {
        device: "kitchen_upper",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "kitchen_lower",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "kitchen_ring",
        state: "on"
      },
      {
        device: "kitchen_hanging",
        state: "on"
      },
      {
        device: "kitchen_dining_nook",
        state: "on",
        brightness: 255,
        rgbw_color: [0, 0, 0, 255]
      },
      {
        device: "dining_abovetable",
        state: "on",
        brightness: 255
      }
    ]
  },

  kitchen_medium: {
    name: "Kitchen - Medium",
    lights: [
      {
        device: "kitchen_upper",
        state: "on",
        brightness: 89,
        rgbw_color: [0, 0, 0, 89]
      },
      {
        device: "kitchen_lower",
        state: "on",
        brightness: 89,
        rgbw_color: [0, 0, 0, 89]
      },
      {
        device: "kitchen_ring",
        state: "off"
      },
      {
        device: "kitchen_hanging",
        state: "off"
      },
      {
        device: "kitchen_dining_nook",
        state: "on",
        brightness: 89,
        rgbw_color: [0, 0, 0, 89]
      },
      {
        device: "dining_abovetable",
        state: "off"
      }
    ]
  },

  kitchen_low: {
    name: "Kitchen - Low",
    lights: [
      {
        device: "kitchen_upper",
        state: "off"
      },
      {
        device: "kitchen_lower",
        state: "on",
        brightness: 20,
        rgbw_color: [0, 0, 0, 20]
      },
      {
        device: "kitchen_ring",
        state: "off"
      },
      {
        device: "kitchen_hanging",
        state: "off"
      },
      {
        device: "kitchen_dining_nook",
        state: "on",
        brightness: 20,
        rgbw_color: [0, 0, 0, 20]
      },
      {
        device: "dining_abovetable",
        state: "off"
      }
    ]
  },

  kitchen_off: {
    name: "Kitchen - Off",
    lights: [
      {
        device: "kitchen_upper",
        state: "off"
      },
      {
        device: "kitchen_lower",
        state: "off"
      },
      {
        device: "kitchen_ring",
        state: "off"
      },
      {
        device: "kitchen_hanging",
        state: "off"
      },
      {
        device: "kitchen_dining_nook",
        state: "off"
      },
      {
        device: "dining_abovetable",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // Bedroom Scenes
  // ============================================================================

  bedroom_high: {
    name: "Bedroom - High",
    lights: [
      {
        device: "bedroom_sconces",
        state: "on",
        brightness: 255
      },
      {
        device: "bedroom_dresser",
        state: "on",
        brightness: 255,
        color_temp_kelvin: 2700
      },
      {
        device: "bedroom_flamingo",
        state: "on",
        brightness: 255
      }
    ],
    switches: {
      bedroom_flamingopower: "on"
    }
  },

  bedroom_medium: {
    name: "Bedroom - Medium",
    lights: [
      {
        device: "bedroom_sconces",
        state: "on",
        brightness: 89
      },
      {
        device: "bedroom_dresser",
        state: "on",
        brightness: 89,
        color_temp_kelvin: 2700
      },
      {
        device: "bedroom_flamingo",
        state: "on",
        brightness: 89
      }
    ],
    switches: {
      bedroom_flamingopower: "on"
    }
  },

  bedroom_low: {
    name: "Bedroom - Low",
    lights: [
      {
        device: "bedroom_sconces",
        state: "on",
        brightness: 20
      },
      {
        device: "bedroom_dresser",
        state: "off"
      },
      {
        device: "bedroom_flamingo",
        state: "off"
      }
    ]
  },

  bedroom_off: {
    name: "Bedroom - Off",
    lights: [
      {
        device: "bedroom_sconces",
        state: "off"
      },
      {
        device: "bedroom_dresser",
        state: "off"
      },
      {
        device: "bedroom_flamingo",
        state: "off"
      }
    ]
  },

  // ============================================================================
  // All Off Scene (Generated)
  // ============================================================================
  // This scene automatically includes all lights, switches, and outlets
  // except those in the blocklist
  ...generateAllOffScene(),
};

/**
 * Generate the "All Off" scene
 *
 * Automatically creates a scene that turns off all lights, switches, and outlets
 * except those in the blocklist.
 *
 * Blocklist: Devices that should NOT be turned off by the all_off scene
 */
function generateAllOffScene(): { all_off: Scene } {
  const blocklist = [
    "bedroom_switch_bedside",  // Bedroom sconces - user requested to exclude
  ];

  const lights: Array<{ device: string; state: "off" }> = [];
  const switches: Record<string, "on" | "off"> = {};

  // Collect all lights (except blocklisted ones)
  for (const [deviceName, device] of Object.entries(devices.lights)) {
    const isWhiteEndpoint =
      deviceName.endsWith("_white") && getPairedDeviceName(deviceName) !== null;
    if (
      !blocklist.includes(deviceName) &&
      !isWhiteEndpoint &&
      device.includeInAllOff !== false
    ) {
      lights.push({
        device: deviceName,
        state: "off"
      });
    }
  }

  // Collect all switches (except blocklisted ones)
  for (const [deviceName, device] of Object.entries(devices.switches)) {
    if (!blocklist.includes(deviceName) && device.includeInAllOff !== false) {
      switches[deviceName] = "off";
    }
  }

  // Collect all outlets (except blocklisted ones)
  for (const [deviceName, device] of Object.entries(devices.outlets)) {
    if (!blocklist.includes(deviceName) && device.includeInAllOff !== false) {
      switches[deviceName] = "off";
    }
  }

  return {
    all_off: {
      name: "All Off",
      lights,
      switches,
    }
  };
}

/**
 * Helper function to get a scene by key
 */
export function getScene(key: string) {
  const scene = scenes[key];
  if (!scene) {
    throw new Error(`Scene not found: ${key}`);
  }
  return scene;
}
