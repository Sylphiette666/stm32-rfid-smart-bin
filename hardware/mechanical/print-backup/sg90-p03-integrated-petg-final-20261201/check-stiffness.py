"""Compare linear deflections for two rod loads on the same clamped interface."""

import argparse
import json
from pathlib import Path

import gmsh
import numpy as np
from scipy.sparse.linalg import splu
from skfem import Basis, ElementTetP1, ElementVector, MeshTet
from skfem.models.elasticity import lame_parameters, linear_elasticity


HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "sg90-p03-integrated-20261201"
MODULUS = 1700.0
POISSON = .37


def mesh_step(path, size):
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("sg90_mount")
        gmsh.model.occ.importShapes(str(path))
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMin", size*.4)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 12)
        gmsh.option.setNumber("Mesh.Algorithm3D", 10)
        gmsh.model.mesh.generate(3)
        tags, coordinates, _ = gmsh.model.mesh.getNodes()
        _, _, element_nodes = gmsh.model.mesh.getElements(3)
        index = np.empty(tags.max()+1, dtype=int)
        index[tags] = np.arange(len(tags))
        return MeshTet(coordinates.reshape(-1, 3).T,
                       index[element_nodes[0]].reshape(-1, 4).T)
    finally:
        gmsh.finalize()


def loads_at_ball(basis, ear_nodes, ball):
    # Transfer a force at the ball to both mounting ears while preserving
    # the force and moment about their common centroid. Reuse virtual work
    # to recover the matching displacement at the ball.
    points = basis.mesh.p[:, ear_nodes].T
    centre = points.mean(axis=0)
    axes = np.eye(3)
    moment_columns = np.cross((points-centre)[:, None, :], axes).transpose(2, 0, 1)
    equilibrium = np.vstack((
        np.tile(axes, len(ear_nodes)), moment_columns.reshape(3, -1),
    ))
    targets = np.vstack((axes, np.cross(ball-centre, axes).T))
    weights = equilibrium.T @ np.linalg.solve(equilibrium @ equilibrium.T, targets)
    loads = np.zeros((basis.N, 3))
    loads[basis.nodal_dofs[:, ear_nodes].T.ravel()] = weights
    return loads


def analyze(directory, mesh_size, ball, directions):
    mesh = mesh_step(directory/"P03_SG90_INTEGRATED.step", mesh_size)
    basis = Basis(mesh, ElementVector(ElementTetP1()))
    x, y, z = mesh.p
    under_washer = abs(z-5) < .001
    under_washer &= np.minimum((x-40)**2, (x-70)**2)+(y-180)**2 < 4.5**2
    free = np.setdiff1d(np.arange(basis.N), basis.nodal_dofs[:, under_washer].ravel())
    ear = np.flatnonzero((abs(y-169) < .09) & (abs(z-185) < 4) &
                         (np.minimum(abs(x+2.95), abs(x-24.55)) < 4))
    stiffness = linear_elasticity(*lame_parameters(MODULUS, POISSON)).assemble(basis)
    solver = splu(stiffness[free][:, free].tocsc())
    loads = loads_at_ball(basis, ear, ball)[free]
    displacements = loads.T @ solver.solve(loads @ directions)
    return {"tetrahedra": mesh.nelements,
            "normal_ball_displacement_xyz_mm": displacements[:, 0].round(4).tolist(),
            "side_ball_displacement_xyz_mm": displacements[:, 1].round(4).tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE/"stiffness-check.json")
    args = parser.parse_args()
    pose = json.loads((HERE/"cad-check.json").read_text())["sampled_poses"][0]
    ball = np.asarray(pose["servo_ball_mm"])
    rod = np.asarray(pose["lid_ball_mm"])-ball
    directions = np.column_stack((rod*(3.46/np.linalg.norm(rod)), [0.0, 1.0, 0.0]))
    levels = []
    for size in (2.2, 1.4):
        levels.append({"mesh_max_size_mm": size,
                       "previous_integrated": analyze(BASELINE, size, ball, directions),
                       "petg_final": analyze(HERE, size, ball, directions)})
    side_before = abs(levels[-1]["previous_integrated"]["side_ball_displacement_xyz_mm"][1])
    side_after = abs(levels[-1]["petg_final"]["side_ball_displacement_xyz_mm"][1])
    result = {
        "model": "comparative linear static isotropic solid, N and mm",
        "elastic_modulus_mpa": MODULUS,
        "poisson_ratio": POISSON,
        "base": "rigidly fixed underside nodes within 4.5 mm of both M3 centres",
        "normal_force_xyz_n": directions[:, 0].round(4).tolist(),
        "side_force_xyz_n": directions[:, 1].tolist(),
        "side_deflection_reduction_percent": round(100*(1-side_after/side_before), 1),
        "mesh_results": levels,
        "limitations": ["No bolt slip, plastic layer interfaces or individual infill paths",
                        "Reference stiffness, not an ultimate-strength or fatigue assessment",
                        "No physical print or load test performed"],
    }
    args.output.write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    main()
