use nsh_core::element::Rows;

/// Interpolation whose samples use original row indices as x coordinates.
#[derive(Clone, Copy)]
pub enum LineInterpolation {
    Natural,
    Monotone,
    Step,
}

impl LineInterpolation {
    /// Produces a paint series with `x` and `value` columns. Pass the original
    /// rows to the plot so hover, keyboard navigation, and ticks use data points.
    pub fn samples(self, values: impl IntoIterator<Item = f64>) -> Option<Rows> {
        let (x, y): (Vec<_>, Vec<_>) = values
            .into_iter()
            .enumerate()
            .filter_map(|(i, value)| value.is_finite().then_some((i as f64, value)))
            .unzip();
        let (xs, ys) = self.coordinates(x, y)?;
        Some(Rows::from_columns(
            xs.len(),
            [("x".into(), xs), ("value".into(), ys)],
        ))
    }

    /// Produces a paint series with shared `x` positions for the `lower` and
    /// `upper` edges of an area. Each input pair is ordered lower, upper.
    pub fn band_samples(self, values: impl IntoIterator<Item = [f64; 2]>) -> Option<Rows> {
        let (x, edges): (Vec<_>, Vec<_>) = values
            .into_iter()
            .enumerate()
            .filter_map(|(i, [lower, upper])| {
                (lower.is_finite() && upper.is_finite()).then_some((i as f64, (lower, upper)))
            })
            .unzip();
        let (lower, upper) = edges.into_iter().unzip();
        let (_, lower) = self.coordinates(x.clone(), lower)?;
        let (xs, upper) = self.coordinates(x, upper)?;
        Some(Rows::from_columns(
            xs.len(),
            [
                ("x".into(), xs),
                ("lower".into(), lower),
                ("upper".into(), upper),
            ],
        ))
    }

    fn coordinates(self, x: Vec<f64>, y: Vec<f64>) -> Option<(Vec<f64>, Vec<f64>)> {
        if x.len() < 2 {
            return None;
        }
        Some(match self {
            Self::Step => steps(&x, &y),
            Self::Natural if x.len() > 2 => {
                let x_controls = natural_control_points(&x);
                let y_controls = natural_control_points(&y);
                cubic_samples(&x, &y, &x_controls, &y_controls, false)?
            }
            Self::Monotone if x.len() > 2 => {
                let x_controls: Vec<_> = x
                    .windows(2)
                    .map(|pair| {
                        let third = (pair[1] - pair[0]) / 3.0;
                        (pair[0] + third, pair[1] - third)
                    })
                    .collect();
                let y_controls = monotone_controls(&x, &y)?;
                cubic_samples(&x, &y, &x_controls, &y_controls, true)?
            }
            _ => (x, y),
        })
    }
}

fn steps(x: &[f64], y: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let mut xs = vec![x[0]];
    let mut ys = vec![y[0]];
    for (pair, values) in x.windows(2).zip(y.windows(2)) {
        let mid = (pair[0] + pair[1]) / 2.0;
        xs.extend([mid, mid, pair[1]]);
        ys.extend([values[0], values[1], values[1]]);
    }
    (xs, ys)
}

/// Returns the two Bézier control coordinates for each interval of a natural
/// cubic spline through the given coordinates.
pub fn natural_control_points(values: &[f64]) -> Vec<(f64, f64)> {
    match values {
        [] | [_] => return Vec::new(),
        [first, last] => {
            let third = (last - first) / 3.0;
            return vec![(first + third, last - third)];
        }
        _ => {}
    }
    let n = values.len() - 1;
    let mut diagonal = vec![4.0; n];
    let mut first: Vec<_> = values.windows(2).map(|p| 4.0 * p[0] + 2.0 * p[1]).collect();
    diagonal[0] = 2.0;
    first[0] = values[0] + 2.0 * values[1];
    diagonal[n - 1] = 7.0;
    first[n - 1] = 8.0 * values[n - 1] + values[n];
    for i in 1..n {
        let lower = if i == n - 1 { 2.0 } else { 1.0 };
        let factor = lower / diagonal[i - 1];
        diagonal[i] -= factor;
        first[i] -= factor * first[i - 1];
    }
    first[n - 1] /= diagonal[n - 1];
    for i in (0..n - 1).rev() {
        first[i] = (first[i] - first[i + 1]) / diagonal[i];
    }
    (0..n)
        .map(|i| {
            let second = if i == n - 1 {
                (values[n] + first[n - 1]) / 2.0
            } else {
                2.0 * values[i + 1] - first[i + 1]
            };
            (first[i], second)
        })
        .collect()
}

fn monotone_controls(x: &[f64], y: &[f64]) -> Option<Vec<(f64, f64)>> {
    let knots: Vec<_> = x.iter().copied().zip(y.iter().copied()).collect();
    let slopes: Vec<_> = knots
        .windows(2)
        .map(|knot| (knot[1].1 - knot[0].1) / (knot[1].0 - knot[0].0))
        .collect();
    if slopes.iter().any(|slope| !slope.is_finite()) {
        return None;
    }
    let mut tangents = vec![0.0; knots.len()];
    for (index, knot) in knots.windows(3).enumerate() {
        let [left, right] = [slopes[index], slopes[index + 1]];
        if (left > 0.0 && right > 0.0) || (left < 0.0 && right < 0.0) {
            let left_span = knot[1].0 - knot[0].0;
            let right_span = knot[2].0 - knot[1].0;
            let total = left_span + right_span;
            let weighted = left * (right_span / total) + right * (left_span / total);
            tangents[index + 1] =
                left.signum() * (2.0 * left.abs().min(right.abs())).min(weighted.abs());
        }
    }
    let last = knots.len() - 1;
    tangents[0] = (3.0 * slopes[0] - tangents[1]) / 2.0;
    tangents[last] = (3.0 * slopes[last - 1] - tangents[last - 1]) / 2.0;
    if tangents.iter().any(|tangent| !tangent.is_finite()) {
        return None;
    }

    Some(
        knots
            .windows(2)
            .zip(tangents.windows(2))
            .map(|(p, m)| {
                let third = (p[1].0 - p[0].0) / 3.0;
                (p[0].1 + third * m[0], p[1].1 - third * m[1])
            })
            .collect(),
    )
}

fn cubic_samples(
    x: &[f64],
    y: &[f64],
    x_controls: &[(f64, f64)],
    y_controls: &[(f64, f64)],
    limit_overshoot: bool,
) -> Option<(Vec<f64>, Vec<f64>)> {
    let steps = if limit_overshoot { 12 } else { 32 };
    let last = x.len() - 1;
    let mut xs = Vec::with_capacity(last * steps + 1);
    let mut ys = Vec::with_capacity(xs.capacity());
    for (i, (&xc, &yc)) in x_controls.iter().zip(y_controls).enumerate() {
        for step in 0..steps {
            let t = step as f64 / steps as f64;
            let x = bezier(x[i], xc, x[i + 1], t);
            let value = bezier(y[i], yc, y[i + 1], t);
            if !x.is_finite() || !value.is_finite() {
                return None;
            }
            xs.push(x);
            ys.push(if limit_overshoot {
                value.clamp(y[i].min(y[i + 1]), y[i].max(y[i + 1]))
            } else {
                value
            });
        }
    }
    xs.push(x[last]);
    ys.push(y[last]);
    Some((xs, ys))
}

fn bezier(start: f64, (left, right): (f64, f64), end: f64, t: f64) -> f64 {
    let s = 1.0 - t;
    s * s * s * start + (3.0 * s * s * t) * left + (3.0 * s * t * t) * right + t * t * t * end
}

#[cfg(test)]
mod interpolation_tests {
    use super::*;

    #[test]
    fn monotone_samples_keep_original_points_and_do_not_overshoot() {
        let values = [1.0, 8.0, 8.0, f64::NAN, 3.0, 6.0];
        let samples = LineInterpolation::Monotone
            .samples(values)
            .expect("enough finite points");
        let xs = samples.column("x").expect("x positions");
        let ys = samples.column("value").expect("interpolated values");
        assert_eq!(xs.len(), ys.len());

        let knots = [(0.0, 1.0), (1.0, 8.0), (2.0, 8.0), (4.0, 3.0), (5.0, 6.0)];
        for (x, y) in knots {
            let index = xs
                .iter()
                .position(|position| *position == x)
                .expect("original point");
            assert_eq!(ys[index], y);
        }
        for segment in knots.windows(2) {
            let [(x0, y0), (x1, y1)] = [segment[0], segment[1]];
            let values: Vec<_> = xs
                .iter()
                .copied()
                .zip(ys.iter().copied())
                .filter_map(|(x, y)| (x0 <= x && x <= x1).then_some(y))
                .collect();
            assert!(values.windows(2).all(|pair| {
                if y0 < y1 {
                    pair[0] <= pair[1]
                } else {
                    pair[0] + f64::EPSILON * 8.0 >= pair[1]
                }
            }));
        }
        assert_eq!(
            LineInterpolation::Monotone
                .samples([1.0, 8.0])
                .and_then(|rows| rows.column("value").map(<[_]>::to_vec)),
            Some(vec![1.0, 8.0]),
        );
        assert!(LineInterpolation::Monotone.samples([f64::NAN; 6]).is_none());
    }

    #[test]
    fn step_samples_turn_at_segment_midpoints() {
        let rows = LineInterpolation::Step
            .samples([5.0, 10.0, 7.0])
            .expect("finite values");
        assert_eq!(
            rows.column("x"),
            Some([0.0, 0.5, 0.5, 1.0, 1.5, 1.5, 2.0].as_slice())
        );
        assert_eq!(
            rows.column("value"),
            Some([5.0, 5.0, 10.0, 10.0, 10.0, 7.0, 7.0].as_slice())
        );
    }

    #[test]
    fn natural_spline_solves_both_segments_and_keeps_knots() {
        assert_eq!(
            natural_control_points(&[0.0, 4.0, 0.0]),
            vec![(2.0, 4.0), (4.0, 2.0)]
        );
        let samples = LineInterpolation::Natural
            .samples([0.0, 4.0, 0.0])
            .expect("finite values");
        assert_eq!(samples.column("x").map(|xs| xs[32]), Some(1.0));
        assert_eq!(samples.column("value").map(|ys| ys[32]), Some(4.0));
    }

    #[test]
    fn area_band_shares_knots_for_both_edges() {
        let band = LineInterpolation::Step
            .band_samples([[1.0, 4.0], [f64::NAN, 9.0], [2.0, 8.0]])
            .expect("two finite edge pairs");
        assert_eq!(band.column("x"), Some([0.0, 1.0, 1.0, 2.0].as_slice()));
        assert_eq!(band.column("lower"), Some([1.0, 1.0, 2.0, 2.0].as_slice()));
        assert_eq!(band.column("upper"), Some([4.0, 4.0, 8.0, 8.0].as_slice()));
    }
}
