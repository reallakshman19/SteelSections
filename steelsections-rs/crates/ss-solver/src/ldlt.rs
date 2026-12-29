use std::collections::VecDeque;

/// Symmetric sparse matrix stored in upper-triangle CSC (row <= col) for Tim Davis's LDL algorithm.
#[derive(Debug, Clone)]
pub struct SymUpperCsc {
    pub n: usize,
    pub col_ptr: Vec<usize>,
    pub row_idx: Vec<usize>,
    pub values: Vec<f64>,
}

impl SymUpperCsc {
    /// Builds a permuted upper-triangle CSC matrix from symmetric triplets `(i, j, v)`.
    /// Only entries with `i >= j` (lower triangle) or `i <= j` (upper triangle) should be supplied once;
    /// duplicates at the same `(row, col)` are summed.
    pub fn from_lower_triplets_permuted(
        n: usize,
        triplets: &[(usize, usize, f64)],
        perm: &[usize], // perm[old] = new
    ) -> Self {
        let mut cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        for &(i, j, v) in triplets {
            if v == 0.0 {
                continue;
            }
            let pi = perm[i];
            let pj = perm[j];
            let (r, c) = if pi <= pj { (pi, pj) } else { (pj, pi) };
            cols[c].push((r, v));
        }
        let mut col_ptr = Vec::with_capacity(n + 1);
        let mut row_idx = Vec::new();
        let mut values = Vec::new();
        col_ptr.push(0);
        for col in cols.iter_mut().take(n) {
            col.sort_unstable_by_key(|&(r, _)| r);
            let mut k = 0;
            while k < col.len() {
                let r = col[k].0;
                let mut sum = col[k].1;
                k += 1;
                while k < col.len() && col[k].0 == r {
                    sum += col[k].1;
                    k += 1;
                }
                row_idx.push(r);
                values.push(sum);
            }
            col_ptr.push(row_idx.len());
        }
        Self {
            n,
            col_ptr,
            row_idx,
            values,
        }
    }

    /// Computes symmetric matrix-vector product `y = A * x` in the *unpermuted* space
    /// directly from lower-triangle triplets (used by Lanczos matvecs).
    pub fn mul_lower_triplets(
        n: usize,
        triplets: &[(usize, usize, f64)],
        x: &[f64],
        y: &mut [f64],
    ) {
        y[..n].fill(0.0);
        for &(i, j, v) in triplets {
            if i == j {
                y[i] += v * x[i];
            } else {
                y[i] += v * x[j];
                y[j] += v * x[i];
            }
        }
    }
}

/// Deterministic Reverse Cuthill-McKee (RCM) fill-reducing ordering on symmetric adjacency graph.
/// Returns `(perm, perm_inv)` where `perm[old] = new` and `perm_inv[new] = old`.
pub fn compute_rcm_ordering(n: usize, lower_edges: &[(usize, usize)]) -> (Vec<usize>, Vec<usize>) {
    let mut adj: Vec<Vec<usize>> = vec![Vec::new(); n];
    for &(i, j) in lower_edges {
        if i != j && i < n && j < n {
            adj[i].push(j);
            adj[j].push(i);
        }
    }
    for nbrs in &mut adj {
        nbrs.sort_unstable();
        nbrs.dedup();
    }

    let mut visited = vec![false; n];
    let mut order = Vec::with_capacity(n);
    let mut queue = VecDeque::new();

    for start_seed in 0..n {
        if visited[start_seed] {
            continue;
        }
        // Pick unvisited node with minimum degree in this component
        let mut start = start_seed;
        let mut min_deg = adj[start].len();
        for u in (start_seed + 1)..n {
            if !visited[u] && adj[u].len() < min_deg {
                min_deg = adj[u].len();
                start = u;
            }
        }
        visited[start] = true;
        queue.push_back(start);
        while let Some(u) = queue.pop_front() {
            order.push(u);
            let mut nbrs: Vec<usize> = adj[u].iter().copied().filter(|&v| !visited[v]).collect();
            nbrs.sort_unstable_by_key(|&v| (adj[v].len(), v));
            for v in nbrs {
                if !visited[v] {
                    visited[v] = true;
                    queue.push_back(v);
                }
            }
        }
    }

    // Reverse for RCM
    order.reverse();
    let mut perm = vec![0usize; n];
    for (new_idx, &old_idx) in order.iter().enumerate() {
        perm[old_idx] = new_idx;
    }
    (perm, order)
}

/// Cached symbolic elimination tree & column counts for Davis simplicial LDLT.
#[derive(Debug, Clone)]
pub struct SymbolicSimplicialLdlt {
    pub n: usize,
    pub perm: Vec<usize>,     // perm[old] = new
    pub perm_inv: Vec<usize>, // perm_inv[new] = old
    pub parent: Vec<Option<usize>>,
    pub l_col_ptr: Vec<usize>,
}

impl SymbolicSimplicialLdlt {
    pub fn analyze(n: usize, lower_edges: &[(usize, usize)]) -> Self {
        let (perm, perm_inv) = compute_rcm_ordering(n, lower_edges);
        let dummy_triplets: Vec<(usize, usize, f64)> =
            lower_edges.iter().map(|&(i, j)| (i, j, 1.0)).collect();
        let a_up = SymUpperCsc::from_lower_triplets_permuted(n, &dummy_triplets, &perm);

        let mut parent: Vec<Option<usize>> = vec![None; n];
        let mut l_nz = vec![0usize; n];
        let mut flag = vec![usize::MAX; n];

        for k in 0..n {
            flag[k] = k;
            l_nz[k] = 0;
            for &row_i in &a_up.row_idx[a_up.col_ptr[k]..a_up.col_ptr[k + 1]] {
                let mut i = row_i;
                if i < k {
                    while flag[i] != k {
                        if parent[i].is_none() {
                            parent[i] = Some(k);
                        }
                        l_nz[i] += 1;
                        flag[i] = k;
                        i = match parent[i] {
                            Some(par) => par,
                            None => break,
                        };
                    }
                }
            }
        }

        let mut l_col_ptr = Vec::with_capacity(n + 1);
        l_col_ptr.push(0);
        for k in 0..n {
            l_col_ptr.push(l_col_ptr[k] + l_nz[k]);
        }

        Self {
            n,
            perm,
            perm_inv,
            parent,
            l_col_ptr,
        }
    }
}

/// Numeric simplicial factorization `P A P^T = L D L^T` preserving full diagonal `d_diag`
/// (including negative & near-zero pivots for exact Sylvester inertia certification).
#[derive(Debug, Clone)]
pub struct NumericSimplicialLdlt {
    pub sym: SymbolicSimplicialLdlt,
    pub l_row_idx: Vec<usize>,
    pub l_values: Vec<f64>,
    pub d_diag: Vec<f64>,
    pub zero_pivot_detected: bool,
}

impl NumericSimplicialLdlt {
    pub fn factorize(
        sym: SymbolicSimplicialLdlt,
        lower_triplets: &[(usize, usize, f64)],
        zero_rel_tol: f64,
    ) -> Self {
        let n = sym.n;
        let a = SymUpperCsc::from_lower_triplets_permuted(n, lower_triplets, &sym.perm);
        let nnz_l = sym.l_col_ptr[n];
        let mut l_row_idx = vec![0usize; nnz_l];
        let mut l_values = vec![0.0_f64; nnz_l];
        let mut d_diag = vec![0.0_f64; n];

        // Scale threshold from max diagonal magnitude of A
        let mut max_diag = 0.0_f64;
        for k in 0..n {
            for p in a.col_ptr[k]..a.col_ptr[k + 1] {
                if a.row_idx[p] == k {
                    max_diag = max_diag.max(a.values[p].abs());
                }
            }
        }
        let zero_eps = zero_rel_tol * max_diag.max(1.0);
        let mut zero_pivot_detected = false;

        let mut y = vec![0.0_f64; n];
        let mut pattern = vec![0usize; n];
        let mut flag = vec![usize::MAX; n];
        let mut l_nz = vec![0usize; n];

        for k in 0..n {
            y[k] = 0.0;
            let mut top = n;
            flag[k] = k;
            l_nz[k] = 0;

            for p in a.col_ptr[k]..a.col_ptr[k + 1] {
                let i = a.row_idx[p];
                if i <= k {
                    y[i] += a.values[p];
                    let mut len = 0usize;
                    let mut cur = i;
                    while flag[cur] != k {
                        pattern[len] = cur;
                        len += 1;
                        flag[cur] = k;
                        cur = match sym.parent[cur] {
                            Some(par) => par,
                            None => break,
                        };
                    }
                    while len > 0 {
                        len -= 1;
                        top -= 1;
                        pattern[top] = pattern[len];
                    }
                }
            }

            let mut d_k = y[k];
            y[k] = 0.0;

            for &i in &pattern[top..n] {
                let yi = y[i];
                y[i] = 0.0;
                let p_start = sym.l_col_ptr[i];
                let p_end = p_start + l_nz[i];
                for p in p_start..p_end {
                    y[l_row_idx[p]] -= l_values[p] * yi;
                }
                let l_ki = if d_diag[i].abs() > zero_eps {
                    yi / d_diag[i]
                } else {
                    0.0
                };
                d_k -= l_ki * yi;
                l_row_idx[p_end] = k;
                l_values[p_end] = l_ki;
                l_nz[i] += 1;
            }

            if !d_k.is_finite() || d_k.abs() <= zero_eps {
                zero_pivot_detected = true;
            }
            d_diag[k] = d_k;
        }

        Self {
            sym,
            l_row_idx,
            l_values,
            d_diag,
            zero_pivot_detected,
        }
    }

    /// Solves `A x = b` in-place from unpermuted `rhs` into unpermuted `x`.
    pub fn solve(&self, rhs: &[f64], x_out: &mut [f64]) {
        let n = self.sym.n;
        let mut w = vec![0.0_f64; n];
        // Permute b -> w = P * b
        for new_i in 0..n {
            w[new_i] = rhs[self.sym.perm_inv[new_i]];
        }
        // Forward solve L * y = w (unit lower triangular)
        for j in 0..n {
            let wj = w[j];
            if wj != 0.0 {
                for p in self.sym.l_col_ptr[j]..self.sym.l_col_ptr[j + 1] {
                    w[self.l_row_idx[p]] -= self.l_values[p] * wj;
                }
            }
        }
        // Diagonal solve D * z = y
        for j in 0..n {
            let dj = self.d_diag[j];
            w[j] = if dj.abs() > 1e-30 { w[j] / dj } else { 0.0 };
        }
        // Backward solve L^T * u = z
        for j in (0..n).rev() {
            let mut sum = w[j];
            for p in self.sym.l_col_ptr[j]..self.sym.l_col_ptr[j + 1] {
                sum -= self.l_values[p] * w[self.l_row_idx[p]];
            }
            w[j] = sum;
        }
        // Unpermute x = P^T * u
        for new_i in 0..n {
            x_out[self.sym.perm_inv[new_i]] = w[new_i];
        }
    }
}
