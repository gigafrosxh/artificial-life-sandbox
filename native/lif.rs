use std::slice::{from_raw_parts, from_raw_parts_mut};

fn integrate_scalar(
    v: &mut [f32], g: &mut [f32], until: &[i64], tick: i64,
    firing: &mut [i32], membrane: f32, decay: f32, coupling: f32,
) -> usize {
    let mut count = 0;
    for (i, ((voltage, current), &blocked_until)) in
        v.iter_mut().zip(g.iter_mut()).zip(until).enumerate()
    {
        if blocked_until <= tick {
            *voltage += (-52.0 - *voltage) * membrane + *current * coupling;
            *current = if current.abs() > 1e-20 { *current * decay } else { 0.0 };
            if *voltage > -45.0 {
                firing[count] = i as i32;
                count += 1;
            }
        }
    }
    count
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn integrate_avx2(
    v: &mut [f32], g: &mut [f32], until: &[i64], tick: i64,
    firing: &mut [i32], membrane: f32, decay: f32, coupling: f32,
) -> usize {
    use std::arch::x86_64::*;
    let mut count = 0;
    let rest = _mm256_set1_ps(-52.0);
    let threshold = _mm256_set1_ps(-45.0);
    let membrane_vector = _mm256_set1_ps(membrane);
    let decay_vector = _mm256_set1_ps(decay);
    let coupling_vector = _mm256_set1_ps(coupling);
    let tiny = _mm256_set1_ps(1e-20);
    let abs = _mm256_castsi256_ps(_mm256_set1_epi32(0x7fff_ffff));
    let step = _mm256_set1_epi64x(tick);
    let select_pairs = _mm256_setr_epi32(0, 2, 4, 6, 0, 2, 4, 6);
    let end = v.len() / 8 * 8;
    for i in (0..end).step_by(8) {
        let voltage = _mm256_loadu_ps(v.as_ptr().add(i));
        let current = _mm256_loadu_ps(g.as_ptr().add(i));
        let end_lo = _mm256_loadu_si256(until.as_ptr().add(i).cast());
        let end_hi = _mm256_loadu_si256(until.as_ptr().add(i + 4).cast());
        let blocked_lo = _mm256_cmpgt_epi64(end_lo, step);
        let blocked_hi = _mm256_cmpgt_epi64(end_hi, step);
        let blocked = _mm256_castsi256_ps(_mm256_blend_epi32::<0xf0>(
            _mm256_permutevar8x32_epi32(blocked_lo, select_pairs),
            _mm256_permutevar8x32_epi32(blocked_hi, select_pairs),
        ));
        let new_voltage = _mm256_add_ps(voltage, _mm256_add_ps(
            _mm256_mul_ps(_mm256_sub_ps(rest, voltage), membrane_vector),
            _mm256_mul_ps(current, coupling_vector),
        ));
        let significant = _mm256_cmp_ps::<_CMP_GT_OQ>(_mm256_and_ps(current, abs), tiny);
        let new_current = _mm256_and_ps(_mm256_mul_ps(current, decay_vector), significant);
        _mm256_storeu_ps(v.as_mut_ptr().add(i), _mm256_blendv_ps(new_voltage, voltage, blocked));
        _mm256_storeu_ps(g.as_mut_ptr().add(i), _mm256_blendv_ps(new_current, current, blocked));
        let crossed = _mm256_cmp_ps::<_CMP_GT_OQ>(new_voltage, threshold);
        let mut mask = _mm256_movemask_ps(_mm256_andnot_ps(blocked, crossed)) as u32;
        while mask != 0 {
            firing[count] = (i + mask.trailing_zeros() as usize) as i32;
            count += 1;
            mask &= mask - 1;
        }
    }
    let tail_count = integrate_scalar(&mut v[end..], &mut g[end..], &until[end..], tick,
                                      &mut firing[count..], membrane, decay, coupling);
    for index in &mut firing[count..count + tail_count] {
        *index += end as i32;
    }
    count + tail_count
}

// The Python caller supplies contiguous arrays and validated graph indices.
#[no_mangle]
pub unsafe extern "C" fn alife_lif_tick(
    size: usize, tick: i64, v_ptr: *mut f32, g_ptr: *mut f32,
    until_ptr: *mut i64, refractory_ptr: *const i64,
    offsets_ptr: *const i32, targets: *const i32, weights: *const f32, gains_ptr: *mut f32,
    due_ptr: *const i32, due_count: usize, kicks_ptr: *const i32, kick_count: usize,
    firing_ptr: *mut i32, membrane: f32, decay: f32, coupling: f32, reward: f64,
) -> usize {
    let v = from_raw_parts_mut(v_ptr, size);
    let g = from_raw_parts_mut(g_ptr, size);
    let until = from_raw_parts_mut(until_ptr, size);
    let refractory = from_raw_parts(refractory_ptr, size);
    let offsets = from_raw_parts(offsets_ptr, size + 1);
    let gains = from_raw_parts_mut(gains_ptr, size);
    let firing = from_raw_parts_mut(firing_ptr, size);
    #[cfg(target_arch = "x86_64")]
    let accelerated = std::arch::is_x86_feature_detected!("avx2")
        .then(|| integrate_avx2(v, g, until, tick, firing, membrane, decay, coupling));
    #[cfg(not(target_arch = "x86_64"))]
    let accelerated: Option<usize> = None;
    let count = accelerated.unwrap_or_else(|| integrate_scalar(v, g, until, tick, firing,
                                                               membrane, decay, coupling));
    for &source in from_raw_parts(due_ptr, due_count) {
        let source = source as usize;
        for edge in offsets[source] as usize..offsets[source + 1] as usize {
            let i = *targets.add(edge) as usize;
            g[i] += *weights.add(edge) * gains[source];
        }
    }
    for &i in from_raw_parts(kicks_ptr, kick_count) {
        v[i as usize] += 68.75;
    }
    for &i in &firing[..count] {
        let i = i as usize;
        v[i] = -52.0;
        g[i] = 0.0;
        until[i] = tick + refractory[i];
        if reward != 0.0 {
            gains[i] = (f64::from(gains[i]) + 0.002 * reward).clamp(0.7, 1.3) as f32;
        }
    }
    count
}
