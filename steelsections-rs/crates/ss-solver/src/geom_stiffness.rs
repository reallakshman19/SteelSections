/// 12x12 local consistent geometric stiffness matrix for a 3D Euler-Bernoulli beam-column.
/// `axial_p_kn`: signed axial force N (> 0 tension, < 0 compression).
pub fn local_geometric_stiffness(
    len: f64,
    axial_p_kn: f64,
    is_truss: bool,
    allow_truss_kg: bool,
) -> [[f64; 12]; 12] {
    let mut kg = [[0.0; 12]; 12];
    if axial_p_kn == 0.0 {
        return kg;
    }

    let p_l = axial_p_kn / len;
    if is_truss {
        if allow_truss_kg {
            for (a, b) in [(1, 7), (2, 8)] {
                kg[a][a] = p_l;
                kg[a][b] = -p_l;
                kg[b][a] = -p_l;
                kg[b][b] = p_l;
            }
        }
        return kg;
    }

    let c1 = 1.2 * p_l;
    let c2 = 0.1 * axial_p_kn;
    let c3 = (2.0 / 15.0) * axial_p_kn * len;
    let c4 = -(1.0 / 30.0) * axial_p_kn * len;

    let xy = [
        [c1, c2, -c1, c2],
        [c2, c3, -c2, c4],
        [-c1, -c2, c1, -c2],
        [c2, c4, -c2, c3],
    ];
    let iy = [1, 5, 7, 11];
    for r in 0..4 {
        for c in 0..4 {
            kg[iy[r]][iy[c]] = xy[r][c];
        }
    }

    let xz = [
        [c1, -c2, -c1, -c2],
        [-c2, c3, c2, c4],
        [-c1, c2, c1, c2],
        [-c2, c4, c2, c3],
    ];
    let iz = [2, 4, 8, 10];
    for r in 0..4 {
        for c in 0..4 {
            kg[iz[r]][iz[c]] = xz[r][c];
        }
    }

    kg
}
