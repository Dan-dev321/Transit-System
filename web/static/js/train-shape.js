// The sizes of trams and trains, in metres. They are apart from train-model.js because the flat
// map needs them too, without loading everything for 3D.

// `shoulder` is how much the top corners are cut off, `nose` how far the ends slope, and `doors`
// is where they are. Real trains are longer: these have fewer carriages.
export const TRAINS = {
  tram: { cars: 3, length: 9.6, width: 2.4, height: 3.3, floor: 0.22, shoulder: 0.25, nose: 1.5, doors: [-1.6, 1.9], sill: 1.05, wire: 1 },
  overground: { cars: 4, length: 16, width: 2.8, height: 3.75, floor: 0.75, shoulder: 0.45, nose: 0.7, doors: [-4.6, 4.6], sill: 1.75, wire: 1 },
  underground: { cars: 4, length: 14, width: 2.65, height: 3.05, floor: 0.6, shoulder: 0.85, nose: 0.35, doors: [-4.6, 0, 4.6], sill: 1.4, wire: -1 },
};
export const GAP_M = 0.45;             // between carriages

export const isTrain = (mode) => mode in TRAINS;
export const carsOf = (mode) => TRAINS[mode].cars;
export const spacingOf = (mode) => TRAINS[mode].length + GAP_M;
export const widthOf = (mode) => TRAINS[mode].width;
