"""Fit one receiving-station camera to all optical actors across the measured recording."""
import itertools

import numpy as np
from pxr import Gf, Usd, UsdGeom


def fitted_camera(stage, transforms, frames, indices):
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default','render'])

    def eight(box):
        lo,hi = tuple(box.GetMin()),tuple(box.GetMax())
        return np.array(list(itertools.product(*zip(lo,hi))),dtype=np.float64)

    projected = []
    poses = np.array([frames[i]['poses'] for i in indices],dtype=np.float64)
    for j,ops in enumerate(transforms):
        local = eight(cache.ComputeUntransformedBound(ops[0].GetAttr().GetPrim()).ComputeAlignedBox())
        q = poses[:,j,None,3:6]
        cross = 2.*np.cross(q,local[None,:,:])
        world = local + poses[:,j,None,6:7] * cross + np.cross(q,cross) + poses[:,j,None,:3]
        projected.append(world.reshape((-1,3)))
    stand = stage.GetPrimAtPath('/World/Transfer/PusherDrive')
    projected.append(eight(cache.ComputeWorldBound(stand).ComputeAlignedBox()))
    points = np.concatenate(projected,axis=0)
    # A three-quarter view down the transfer axis shows the rearward retreat,
    # the free tote on its receiver and the pusher on the opposite side.
    # The production outfeed is 2.20 m farther north at Receiving B. Its
    # north-facing station lens would sit behind a beam from the optical
    # warehouse. Photograph the roller bed from the open south aisle.
    powered = bool(stage.GetPrimAtPath('/World/Transfer/ReceivingTable/Roll000'))
    look = np.array([.77,2.65,-1.70] if powered else [.89,-2.65,-1.83])
    look /= np.linalg.norm(look)
    right = np.cross(look,np.array([0.,0.,1.]))
    right /= np.linalg.norm(right)
    up = np.cross(right,look)
    basis = np.array([right,up,look])
    local = points @ basis.T
    midpoint = (local.max(axis=0)+local.min(axis=0))*.5
    centered = local-midpoint
    focal = 39.
    aperture = np.array([36.,20.25])
    inset = .070
    # Distances are axial. Objects on the near side of the scene require
    # more sensor area than objects at the target plane.
    needed = np.abs(centered[:,:2]) * (2*focal/(aperture*(1.-2.*inset)))
    distance = max(1.,float((needed-centered[:,2:3]).max()))
    normalized = .5+centered[:,:2]*focal/((distance+centered[:,2:3])*aperture)
    margin = min(float(normalized.min()),1.-float(normalized.max()))
    if not np.isfinite(normalized).all() or margin < inset-.00001:
        raise ValueError('A measured vehicle, receiving cell or pusher is clipped')
    target = midpoint @ basis
    eye = target-look*distance
    return Gf.Vec3d(*eye),Gf.Vec3d(*target),focal,{
        'frame_count':len(indices),'actors':len(transforms),'margin_fraction':margin,
        'method':'Eight corners of each visible actor-local bound at every measured movie pose, plus the stationary drive.'}
