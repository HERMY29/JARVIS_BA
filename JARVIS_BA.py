bl_info = {
    "name": "JARVIS",
    "author": "Hermy",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar (N) > JARVIS",
    "description": "Herramientas de nombres, edición, organización y exportación por lotes.",
    "category": "3D View",
}

import ast
import os
import re

import bmesh
import bpy
import mathutils

# ------------------------------------------------------------------------
# FUNCIONES AUXILIARES
# ------------------------------------------------------------------------
def get_outliner_selection(context):
    items = []
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'OUTLINER':
                for region in area.regions:
                    if region.type == 'WINDOW':
                        if hasattr(context, "temp_override"):
                            with context.temp_override(window=window, area=area, region=region):
                                ids = getattr(context, "selected_ids", [])
                                if ids:
                                    for item in ids:
                                        items.append(item)
    return list(set(items))


KNOWN_PREFIXES = ("BLK_", "HP_", "LP_", "UV_", "UN_")
CUSTOM_KEY = "jarvis_prefix"  # recuerda el prefijo personalizado de cada elemento


def split_prefix(item, name):
    """Separa el prefijo (personalizado o fijo) del resto del nombre."""
    custom = item.get(CUSTOM_KEY, "")
    for prefix in (custom,) + KNOWN_PREFIXES:
        if prefix and name.startswith(prefix):
            return prefix, name[len(prefix):]
    return "", name


# ------------------------------------------------------------------------
# OPERADORES: NOMBRES
# ------------------------------------------------------------------------
class JARVIS_OT_manage_prefixes(bpy.types.Operator):
    bl_idname = "jarvis.manage_prefixes"
    bl_label = "Gestionar Prefijos"
    bl_description = "Añade, modifica o borra prefijos de los elementos seleccionados"
    bl_options = {'REGISTER', 'UNDO'}

    prefix: bpy.props.StringProperty()

    def execute(self, context):
        elementos = list(context.selected_objects)
        
        outliner_items = get_outliner_selection(context)
        for item in outliner_items:
            if hasattr(item, "name") and item not in elementos:
                elementos.append(item)

        if not elementos:
            self.report({'WARNING'}, "No hay objetos o colecciones seleccionadas")
            return {'CANCELLED'}

        new_prefix = "" if self.prefix == "REMOVE" else self.prefix.strip()

        for item in elementos:
            _, base = split_prefix(item, item.name)
            # Evita duplicar un prefijo que ya se haya escrito a mano
            if new_prefix and base.startswith(new_prefix):
                base = base[len(new_prefix):]
            item.name = new_prefix + base

            if new_prefix and new_prefix not in KNOWN_PREFIXES:
                item[CUSTOM_KEY] = new_prefix
            elif CUSTOM_KEY in item:
                del item[CUSTOM_KEY]

        self.report({'INFO'}, f"Prefijos actualizados en {len(elementos)} elementos")
        return {'FINISHED'}


class JARVIS_OT_format_text(bpy.types.Operator):
    bl_idname = "jarvis.format_text"
    bl_label = "Dar Formato"
    bl_description = "Quita espacios y capitaliza primera letra sin arruinar mayúsculas existentes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        elementos = list(context.selected_objects)
        
        outliner_items = get_outliner_selection(context)
        for item in outliner_items:
            if hasattr(item, "name") and item not in elementos:
                elementos.append(item)

        if not elementos:
            self.report({'WARNING'}, "No hay objetos o colecciones seleccionadas")
            return {'CANCELLED'}

        for item in elementos:
            clean_name = re.sub(r'(?:\.\d+)+$', '', item.name)
            prefix, clean_name = split_prefix(item, clean_name)

            palabras = clean_name.split(" ")
            clean_name = "".join([w[0].upper() + w[1:] for w in palabras if w])
            
            item.name = prefix + clean_name

        self.report({'INFO'}, f"Formato aplicado a {len(elementos)} elementos")
        return {'FINISHED'}


class JARVIS_OT_strip_suffixes(bpy.types.Operator):
    bl_idname = "jarvis.strip_suffixes"
    bl_label = "Limpiar Sufijos"
    bl_description = "Borra números, puntos y espacios al final del nombre en objetos y colecciones"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        elementos = list(context.selected_objects)
        
        outliner_items = get_outliner_selection(context)
        for item in outliner_items:
            if hasattr(item, "name") and item not in elementos:
                elementos.append(item)

        if not elementos:
            self.report({'WARNING'}, "No hay objetos o colecciones seleccionadas")
            return {'CANCELLED'}

        for item in elementos:
            nuevo_nombre = re.sub(r'[\.\s\d]+$', '', item.name)
            if nuevo_nombre:
                item.name = nuevo_nombre

        self.report({'INFO'}, f"Sufijos borrados en {len(elementos)} elementos")
        return {'FINISHED'}


class JARVIS_OT_rename_from_active(bpy.types.Operator):
    bl_idname = "jarvis.rename_from_active"
    bl_label = "Nombrar como Activo"
    bl_description = "Renombra los objetos seleccionados tomando como base el nombre del objeto activo"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        active_obj = context.active_object
        selected_objs = context.selected_objects

        if not active_obj or active_obj not in selected_objs:
            self.report({'WARNING'}, "Debes tener un objeto activo seleccionado")
            return {'CANCELLED'}
        
        if len(selected_objs) < 2:
            self.report({'WARNING'}, "Selecciona al menos dos objetos")
            return {'CANCELLED'}

        base_name = active_obj.name

        for obj in selected_objs:
            if obj != active_obj:
                obj.name = base_name

        self.report({'INFO'}, f"Objetos renombrados en base a '{base_name}'")
        return {'FINISHED'}


# ------------------------------------------------------------------------
# OPERADORES: EDICIÓN
# ------------------------------------------------------------------------
class JARVIS_OT_pivot_to_bottom(bpy.types.Operator):
    bl_idname = "jarvis.pivot_to_bottom"
    bl_label = "Origen a la Base"
    bl_description = "Mueve el origen a la parte inferior del objeto (eje Z), manteniendo X e Y"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
            
        selected_objs = context.selected_objects.copy()
        if not selected_objs:
            self.report({'WARNING'}, "Selecciona al menos un objeto")
            return {'CANCELLED'}
            
        saved_cursor = context.scene.cursor.location.copy()
        
        for obj in selected_objs:
            if obj.type not in {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT'}:
                continue
                
            bbox_corners = [obj.matrix_world @ mathutils.Vector(corner) for corner in obj.bound_box]
            min_z = min(corner.z for corner in bbox_corners)
            
            context.scene.cursor.location = (obj.location.x, obj.location.y, min_z)
            
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            context.view_layer.objects.active = obj
            
            bpy.ops.object.origin_set(type='ORIGIN_CURSOR')

        for obj in selected_objs:
            obj.select_set(True)
        context.scene.cursor.location = saved_cursor
        
        self.report({'INFO'}, f"Origen ajustado a la base en {len(selected_objs)} objetos")
        return {'FINISHED'}


class JARVIS_OT_pivot_to_selection(bpy.types.Operator):
    bl_idname = "jarvis.pivot_to_selection"
    bl_label = "Origen a Selección"
    bl_description = "Coloca el origen en el centro de la geometría seleccionada en Modo Edición"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode != 'EDIT_MESH':
            self.report({'WARNING'}, "Debes estar en Modo Edición y tener una selección")
            return {'CANCELLED'}
            
        saved_cursor = context.scene.cursor.location.copy()
        
        try:
            bpy.ops.view3d.snap_cursor_to_selected()
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        finally:
            context.scene.cursor.location = saved_cursor
            bpy.ops.object.mode_set(mode='EDIT')
            
        self.report({'INFO'}, "Origen reubicado en la selección")
        return {'FINISHED'}


class JARVIS_OT_select_by_z_height(bpy.types.Operator):
    bl_idname = "jarvis.select_by_z_height"
    bl_label = "Seleccionar por Altura"
    bl_description = "Selecciona toda la geometría o puntos de curva que compartan la misma altura Z (Requiere Modo Edición)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'EDIT_CURVE'}

    def execute(self, context):
        obj = context.edit_object
        tolerance = 0.0001

        # Caso: Malla
        if obj.type == 'MESH':
            me = obj.data
            bm = bmesh.from_edit_mesh(me)
            mode = context.tool_settings.mesh_select_mode

            if mode[2]:  # Caras
                selected = [f for f in bm.faces if f.select]
                if not selected:
                    self.report({'WARNING'}, "Selecciona al menos una cara")
                    return {'CANCELLED'}
                target_zs = [f.calc_center_median().z for f in selected]
                for f in bm.faces:
                    for tz in target_zs:
                        if abs(f.calc_center_median().z - tz) < tolerance:
                            f.select = True
                            break
            elif mode[1]:  # Aristas
                selected = [e for e in bm.edges if e.select]
                if not selected:
                    self.report({'WARNING'}, "Selecciona al menos una arista")
                    return {'CANCELLED'}
                def calc_edge_z(edge):
                    return sum((v.co.z for v in edge.verts)) / 2.0
                target_zs = [calc_edge_z(e) for e in selected]
                for e in bm.edges:
                    for tz in target_zs:
                        if abs(calc_edge_z(e) - tz) < tolerance:
                            e.select = True
                            break
            else:  # Vértices
                selected = [v for v in bm.verts if v.select]
                if not selected:
                    self.report({'WARNING'}, "Selecciona al menos un vértice")
                    return {'CANCELLED'}
                target_zs = [v.co.z for v in selected]
                for v in bm.verts:
                    for tz in target_zs:
                        if abs(v.co.z - tz) < tolerance:
                            v.select = True
                            break
            bmesh.update_edit_mesh(me)

        # Caso: Curva
        elif obj.type == 'CURVE':
            curve = obj.data
            target_zs = []

            for spline in curve.splines:
                if spline.type == 'BEZIER':
                    for bp in spline.bezier_points:
                        if bp.select_control_point:
                            target_zs.append(bp.co.z)
                else:
                    for p in spline.points:
                        if p.select:
                            target_zs.append(p.co.z)

            if not target_zs:
                self.report({'WARNING'}, "Selecciona al menos un punto de la curva")
                return {'CANCELLED'}

            for spline in curve.splines:
                if spline.type == 'BEZIER':
                    for bp in spline.bezier_points:
                        for tz in target_zs:
                            if abs(bp.co.z - tz) < tolerance:
                                bp.select_control_point = True
                                bp.select_left_handle = True
                                bp.select_right_handle = True
                                break
                else:
                    for p in spline.points:
                        for tz in target_zs:
                            if abs(p.co.z - tz) < tolerance:
                                p.select = True
                                break

        self.report({'INFO'}, "Se ha seleccionado toda la geometría/puntos a la misma altura")
        return {'FINISHED'}


class JARVIS_OT_overwrite_transform_orientation(bpy.types.Operator):
    bl_idname = "jarvis.overwrite_transform_orientation"
    bl_label = "Nueva orientación"
    bl_description = "Crea y sobrescribe una orientación personalizada basada en la selección actual"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            bpy.ops.transform.create_orientation(name="Custom Orientation", use=True, overwrite=True)
            self.report({'INFO'}, "Orientación personalizada creada/sobrescrita")
            return {'FINISHED'}
        except Exception as e:
            self.report({'WARNING'}, "Selecciona una arista, vértice o cara en Modo Edición")
            return {'CANCELLED'}


# ------------------------------------------------------------------------
# OPERADORES: LIMPIEZA DE MALLA
# ------------------------------------------------------------------------
class JARVIS_OT_clear_custom_normals(bpy.types.Operator):
    bl_idname = "jarvis.clear_custom_normals"
    bl_label = "Borrar Custom Normals"
    bl_description = "Ejecuta Clear Custom Split Normals Data en cada objeto seleccionado"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        meshes = [o for o in context.selected_objects if o.type == 'MESH']
        if not meshes:
            self.report({'WARNING'}, "Selecciona al menos una malla")
            return {'CANCELLED'}

        original = context.view_layer.objects.active
        previous_mode = original.mode if original else 'OBJECT'
        if previous_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        cleared = 0
        for obj in meshes:
            if not obj.data.has_custom_normals:
                continue
            context.view_layer.objects.active = obj
            if 'FINISHED' in bpy.ops.mesh.customdata_custom_splitnormals_clear():
                cleared += 1

        context.view_layer.objects.active = original
        if previous_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=previous_mode)

        self.report({'INFO'}, f"Custom normals borradas en {cleared} de {len(meshes)} objeto(s)")
        return {'FINISHED'}


class JARVIS_OT_select_ngons(bpy.types.Operator):
    bl_idname = "jarvis.select_ngons"
    bl_label = "Detectar Ngons"
    bl_description = "Entra en Edit Mode y selecciona las caras de más de 4 lados"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        meshes = [o for o in context.selected_objects if o.type == 'MESH']
        if not meshes:
            self.report({'WARNING'}, "Selecciona al menos una malla")
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        context.view_layer.objects.active = meshes[0]
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.mesh.select_face_by_sides(number=4, type='GREATER', extend=True)

        total = 0
        for obj in context.objects_in_mode_unique_data:
            obj.update_from_editmode()
            total += obj.data.total_face_sel

        self.report({'INFO'}, f"Ngons encontrados: {total}")
        return {'FINISHED'}


# ------------------------------------------------------------------------
# OPERADORES: ORGANIZACIÓN
# ------------------------------------------------------------------------
class JARVIS_OT_collections_from_objects(bpy.types.Operator):
    bl_idname = "jarvis.collections_from_objects"
    bl_label = "Añadir a colección propia"
    bl_description = "Crea una colección para cada objeto con su nombre y lo mueve dentro"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        objetos = context.selected_objects
        if not objetos:
            return {'CANCELLED'}

        for obj in objetos:
            colecciones_actuales = list(obj.users_collection)
            for col_padre in colecciones_actuales:
                nueva_col = bpy.data.collections.new(obj.name)
                col_padre.children.link(nueva_col)
                nueva_col.objects.link(obj)
                col_padre.objects.unlink(obj)
        self.report({'INFO'}, f"Organizados {len(objetos)} objetos en colecciones")
        return {'FINISHED'}


class JARVIS_OT_align_in_row(bpy.types.Operator):
    bl_idname = "jarvis.align_in_row"
    bl_label = "Ordenar en Fila"
    bl_description = "Acomoda los objetos separándolos por su geometría a partir del activo"
    bl_options = {'REGISTER', 'UNDO'}

    axis: bpy.props.EnumProperty(
        name="Eje",
        description="Eje hacia el cual extender la fila",
        items=[
            ('X', "X", "Eje X positivo"),
            ('-X', "-X", "Eje X negativo"),
            ('Y', "Y", "Eje Y positivo"),
            ('-Y', "-Y", "Eje Y negativo"),
            ('Z', "Z", "Eje Z positivo"),
            ('-Z', "-Z", "Eje Z negativo"),
        ],
        default='-Y'
    )

    offset: bpy.props.FloatProperty(
        name="Separación",
        description="Distancia libre entre la geometría de los objetos",
        default=0.3,
        unit='LENGTH'
    )
    
    alinear_ejes: bpy.props.BoolProperty(
        name="Alinear en línea recta",
        description="Alinea los demás ejes con el objeto activo (como la versión anterior)",
        default=False
    )

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=280)

    def execute(self, context):
        active_obj = context.active_object
        selected_objs = [obj for obj in context.selected_objects]

        if not active_obj or active_obj not in selected_objs:
            self.report({'WARNING'}, "Debes tener un objeto activo seleccionado")
            return {'CANCELLED'}

        if len(selected_objs) < 2:
            self.report({'WARNING'}, "Selecciona al menos dos objetos")
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        # El activo siempre es la punta de la fila
        other_objs = [obj for obj in selected_objs if obj != active_obj]
        other_objs.sort(key=lambda o: o.name)
        ordered_objs = [active_obj] + other_objs

        # Mapeo de ejes: (índice 0:X, 1:Y, 2:Z, signo)
        axis_info = {
            'X':  (0,  1.0),
            '-X': (0, -1.0),
            'Y':  (1,  1.0),
            '-Y': (1, -1.0),
            'Z':  (2,  1.0),
            '-Z': (2, -1.0),
        }
        axis_idx, sign = axis_info[self.axis]

        def get_bbox_min_max(obj, idx):
            corners = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
            vals = [c[idx] for c in corners]
            return min(vals), max(vals)

        # Calculamos el borde del objeto activo
        act_min, act_max = get_bbox_min_max(active_obj, axis_idx)
        current_edge = act_max if sign > 0 else act_min

        for obj in ordered_objs[1:]:
            # Obtenemos las distancias de la geometría respecto a su origen
            obj_min, obj_max = get_bbox_min_max(obj, axis_idx)
            rel_min = obj_min - obj.location[axis_idx]
            rel_max = obj_max - obj.location[axis_idx]

            # Opción para forzar la línea recta en los demás ejes
            if self.alinear_ejes:
                for i in range(3):
                    if i != axis_idx:
                        obj.location[i] = active_obj.location[i]

            # Lo empujamos sobre el eje deseado calculando el espacio (offset)
            if sign > 0:
                obj.location[axis_idx] = current_edge + self.offset - rel_min
                current_edge = obj.location[axis_idx] + rel_max
            else:
                obj.location[axis_idx] = current_edge - self.offset - rel_max
                current_edge = obj.location[axis_idx] + rel_min

        self.report({'INFO'}, f"{len(ordered_objs)} objetos en fila con {self.offset}m de separación")
        return {'FINISHED'}


# ------------------------------------------------------------------------
# OPERADORES: EXPORTACIÓN
# ------------------------------------------------------------------------
class JARVIS_OT_acomodar_unreal(bpy.types.Operator):
    bl_idname = "jarvis.acomodar_unreal"
    bl_label = "Acomodar a origen"
    bl_description = "Mueve los objetos a 0 en X e Y, sin tocar Z, origen, rotación ni escala"
    bl_options = {'REGISTER', 'UNDO'}

    num_objetos: bpy.props.IntProperty(default=0)

    def invoke(self, context, event):
        self.num_objetos = len(context.selected_objects)
        if self.num_objetos == 0:
            self.report({'WARNING'}, "No hay objetos seleccionados")
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=350)

    def draw(self, context):
        layout = self.layout
        layout.label(text=f"¿Estás seguro de procesar los siguientes {self.num_objetos} objetos?", icon='QUESTION')

    def execute(self, context):
        def depth(obj):
            return 0 if obj.parent is None else 1 + depth(obj.parent)

        # Primero los padres, para que no vuelvan a desplazar a sus hijos
        for obj in sorted(context.selected_objects, key=depth):
            context.view_layer.update()
            matrix = obj.matrix_world.copy()
            matrix.translation.x = 0.0
            matrix.translation.y = 0.0
            obj.matrix_world = matrix

        return {'FINISHED'}


_PRESET_DIR = "operator/export_scene.fbx/"
_PRESET_CACHE = []  # Blender exige conservar las cadenas de un Enum dinámico
_AXES = [(a, a, "") for a in ('X', 'Y', 'Z', '-X', '-Y', '-Z')]
_SHOWN = (
    "global_scale", "apply_scale_options", "axis_forward", "axis_up", "apply_unit_scale",
    "use_space_transform", "bake_space_transform", "mesh_smooth_type", "use_mesh_modifiers",
    "use_subsurf", "use_mesh_edges", "use_triangles", "use_tspace", "use_custom_props",
    "bake_anim", "path_mode", "embed_textures",
)


def _preset_items(self, context):
    """Lista los presets FBX que el usuario tiene guardados."""
    _PRESET_CACHE.clear()
    _PRESET_CACHE.append(("NONE", "Sin preset", "Ajustes por defecto de Blender"))
    seen = set()
    for folder in bpy.utils.preset_paths(_PRESET_DIR):
        for filename in sorted(os.listdir(folder)):
            name, ext = os.path.splitext(filename)
            if ext == ".py" and name not in seen:
                seen.add(name)
                _PRESET_CACHE.append((os.path.join(folder, filename), name.replace("_", " "), ""))
    return _PRESET_CACHE


def _read_preset(path):
    """Lee las líneas 'op.ajuste = valor' de un preset sin ejecutar el archivo."""
    values = {}
    if path == "NONE" or not os.path.isfile(path):
        return values
    with open(path, encoding="utf-8") as file:
        for line in file:
            match = re.match(r"op\.(\w+)\s*=\s*(.+)", line.strip())
            if match:
                try:
                    values[match.group(1)] = ast.literal_eval(match.group(2))
                except (ValueError, SyntaxError):
                    pass
    return values


def _load_preset(self, context):
    """Muestra en el panel los valores del preset elegido."""
    values = _read_preset(self.preset)
    for name in _SHOWN:
        self.property_unset(name)
        if name in values:
            try:
                setattr(self, name, values[name])
            except (TypeError, ValueError):
                pass


class JARVIS_OT_batch_export(bpy.types.Operator):
    bl_idname = "jarvis.batch_export"
    bl_label = "Batch Export"
    bl_description = "Exporta cada malla seleccionada en su propio FBX, con los ajustes o preset que elijas"
    bl_options = {'REGISTER'}

    directory: bpy.props.StringProperty(subtype='DIR_PATH')
    filter_folder: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

    preset: bpy.props.EnumProperty(name="Preset", items=_preset_items, update=_load_preset)

    # Los valores iniciales son los mismos que trae el exportador FBX de Blender
    global_scale: bpy.props.FloatProperty(name="Escala", default=1.0, min=0.001, max=1000.0)
    apply_scale_options: bpy.props.EnumProperty(name="Apply Scalings", items=[
        ('FBX_SCALE_NONE', "All Local", ""), ('FBX_SCALE_UNITS', "FBX Units Scale", ""),
        ('FBX_SCALE_CUSTOM', "FBX Custom Scale", ""), ('FBX_SCALE_ALL', "FBX All", "")])
    axis_forward: bpy.props.EnumProperty(name="Forward", items=_AXES, default='-Z')
    axis_up: bpy.props.EnumProperty(name="Up", items=_AXES, default='Y')
    apply_unit_scale: bpy.props.BoolProperty(name="Apply Unit", default=True)
    use_space_transform: bpy.props.BoolProperty(name="Use Space Transform", default=True)
    bake_space_transform: bpy.props.BoolProperty(name="Apply Transform", default=False)
    mesh_smooth_type: bpy.props.EnumProperty(name="Smoothing", items=[
        ('OFF', "Normals Only", ""), ('FACE', "Face", ""), ('EDGE', "Edge", "")])
    use_mesh_modifiers: bpy.props.BoolProperty(name="Apply Modifiers", default=True)
    use_subsurf: bpy.props.BoolProperty(name="Export Subdivision Surface", default=False)
    use_mesh_edges: bpy.props.BoolProperty(name="Loose Edges", default=False)
    use_triangles: bpy.props.BoolProperty(name="Triangulate Faces", default=False)
    use_tspace: bpy.props.BoolProperty(name="Tangent Space", default=False)
    use_custom_props: bpy.props.BoolProperty(name="Custom Properties", default=False)
    bake_anim: bpy.props.BoolProperty(name="Bake Animation", default=True)
    path_mode: bpy.props.EnumProperty(name="Path Mode", items=[
        ('AUTO', "Auto", ""), ('ABSOLUTE', "Absolute", ""), ('RELATIVE', "Relative", ""),
        ('MATCH', "Match", ""), ('STRIP', "Strip Path", ""), ('COPY', "Copy", "")])
    embed_textures: bpy.props.BoolProperty(name="Embed Textures", default=False)

    def invoke(self, context, event):
        if not any(o.type == 'MESH' for o in context.selected_objects):
            self.report({'WARNING'}, "Selecciona al menos una malla")
            return {'CANCELLED'}
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, "preset")

        groups = (
            ("Include", ("use_custom_props",)),
            ("Transform", ("global_scale", "apply_scale_options", "axis_forward", "axis_up",
                           "apply_unit_scale", "use_space_transform", "bake_space_transform")),
            ("Geometry", ("mesh_smooth_type", "use_subsurf", "use_mesh_modifiers",
                          "use_mesh_edges", "use_triangles", "use_tspace")),
            ("Animación y texturas", ("bake_anim", "path_mode", "embed_textures")),
        )
        for title, names in groups:
            box = layout.box()
            box.label(text=title)
            for name in names:
                box.prop(self, name)

    def execute(self, context):
        meshes = [o for o in context.selected_objects if o.type == 'MESH']
        if not meshes or not self.directory:
            self.report({'WARNING'}, "Falta seleccionar mallas o carpeta")
            return {'CANCELLED'}

        # Primero el preset completo, después lo que se ve (y se pudo editar) en el panel
        options = _read_preset(self.preset)
        for name in _SHOWN:
            options[name] = getattr(self, name)

        # Siempre: un archivo por objeto y solo ese objeto
        options.update(use_selection=True, use_visible=False, use_active_collection=False,
                       object_types={'MESH'}, batch_mode='OFF')
        valid = bpy.ops.export_scene.fbx.get_rna_type().properties.keys()
        options = {k: v for k, v in options.items() if k in valid and k != "filepath"}

        original = context.view_layer.objects.active
        previous_mode = original.mode if original else 'OBJECT'
        if previous_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        everything = list(context.selected_objects)
        try:
            for obj in everything:
                obj.select_set(False)
            for obj in meshes:
                obj.select_set(True)
                context.view_layer.objects.active = obj
                path = os.path.join(self.directory, bpy.path.clean_name(obj.name) + ".fbx")
                bpy.ops.export_scene.fbx(filepath=path, **options)
                obj.select_set(False)
        finally:
            for obj in everything:
                obj.select_set(True)
            context.view_layer.objects.active = original
            if previous_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode=previous_mode)

        self.report({'INFO'}, f"{len(meshes)} archivo(s) FBX exportados")
        return {'FINISHED'}


# ------------------------------------------------------------------------
# INTERFAZ
# ------------------------------------------------------------------------
class JARVIS_Panel:
    """Ajustes comunes de todos los paneles."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "JARVIS"


class JARVIS_PT_main(JARVIS_Panel, bpy.types.Panel):
    bl_label = "JARVIS"
    bl_idname = "JARVIS_PT_main"

    def draw(self, context):
        pass


class JARVIS_PT_names(JARVIS_Panel, bpy.types.Panel):
    bl_label = "Nombres"
    bl_idname = "JARVIS_PT_names"
    bl_parent_id = "JARVIS_PT_main"
    bl_order = 0

    def draw_header(self, context):
        self.layout.label(text="", icon='SORTALPHA')

    def draw(self, context):
        layout = self.layout

        col = layout.column(align=True)
        col.label(text="Prefijo")
        for group in (("BLK_", "HP_", "LP_"), ("UV_", "UN_")):
            row = col.row(align=True)
            row.scale_y = 1.2
            for prefix in group:
                row.operator("jarvis.manage_prefixes", text=prefix).prefix = prefix
        # "row" es la segunda fila: el botón de borrar queda junto a UV_ y UN_
        row.operator("jarvis.manage_prefixes", text="Borrar", icon='X').prefix = "REMOVE"

        col = layout.column(align=True)
        col.label(text="Prefijo personalizado")
        row = col.row(align=True)
        row.prop(context.scene, "jarvis_prefix", text="")
        sub = row.row(align=True)
        sub.enabled = bool(context.scene.jarvis_prefix.strip())
        sub.operator("jarvis.manage_prefixes", text="Aplicar", icon='CHECKMARK').prefix = context.scene.jarvis_prefix

        col = layout.column(align=True)
        col.label(text="Limpieza")
        col.operator("jarvis.format_text", icon='OUTLINER_DATA_FONT')
        col.operator("jarvis.strip_suffixes", icon='BACK')
        col.operator("jarvis.rename_from_active", icon='COPYDOWN')


class JARVIS_PT_edit(JARVIS_Panel, bpy.types.Panel):
    bl_label = "Edición"
    bl_idname = "JARVIS_PT_edit"
    bl_parent_id = "JARVIS_PT_main"
    bl_order = 1

    def draw_header(self, context):
        self.layout.label(text="", icon='EDITMODE_HLT')

    def draw(self, context):
        layout = self.layout

        col = layout.column(align=True)
        col.label(text="Origen")
        row = col.row(align=True)
        row.scale_y = 1.3
        row.operator("jarvis.pivot_to_bottom", text="A la base", icon='TRIA_DOWN_BAR')
        sub = row.row(align=True)
        sub.enabled = context.mode == 'EDIT_MESH'
        sub.operator("jarvis.pivot_to_selection", text="A selección", icon='PIVOT_CURSOR')

        col = layout.column(align=True)
        col.label(text="Selección y orientación")
        col.operator("jarvis.select_by_z_height", text="Seleccionar altura", icon='FACESEL')
        col.operator("jarvis.overwrite_transform_orientation", icon='ORIENTATION_LOCAL')

        col = layout.column(align=True)
        col.label(text="Malla")
        col.operator("jarvis.select_ngons", icon='MESH_DATA')
        col.operator("jarvis.clear_custom_normals", icon='NORMALS_FACE')


class JARVIS_PT_organize(JARVIS_Panel, bpy.types.Panel):
    bl_label = "Organización"
    bl_idname = "JARVIS_PT_organize"
    bl_parent_id = "JARVIS_PT_main"
    bl_order = 2

    def draw_header(self, context):
        self.layout.label(text="", icon='OUTLINER')

    def draw(self, context):
        col = self.layout.column(align=True)
        col.scale_y = 1.2
        col.operator("jarvis.collections_from_objects", icon='OUTLINER_COLLECTION')
        col.operator("jarvis.align_in_row", icon='ALIGN_JUSTIFY')


class JARVIS_PT_export(JARVIS_Panel, bpy.types.Panel):
    bl_label = "Exportación"
    bl_idname = "JARVIS_PT_export"
    bl_parent_id = "JARVIS_PT_main"
    bl_order = 3

    def draw_header(self, context):
        self.layout.label(text="", icon='EXPORT')

    def draw(self, context):
        col = self.layout.column(align=True)
        col.operator("jarvis.acomodar_unreal", icon='OBJECT_ORIGIN')
        col.separator()
        row = col.row()
        row.scale_y = 1.5
        row.operator("jarvis.batch_export", icon='EXPORT')


# ------------------------------------------------------------------------
# REGISTRO
# ------------------------------------------------------------------------
classes = (
    JARVIS_OT_manage_prefixes,
    JARVIS_OT_format_text,
    JARVIS_OT_strip_suffixes,
    JARVIS_OT_rename_from_active,
    JARVIS_OT_pivot_to_bottom,
    JARVIS_OT_pivot_to_selection,
    JARVIS_OT_select_by_z_height,
    JARVIS_OT_overwrite_transform_orientation,
    JARVIS_OT_collections_from_objects,
    JARVIS_OT_align_in_row,
    JARVIS_OT_acomodar_unreal,
    JARVIS_OT_batch_export,
    JARVIS_OT_clear_custom_normals,
    JARVIS_OT_select_ngons,
    JARVIS_PT_main,
    JARVIS_PT_names,
    JARVIS_PT_edit,
    JARVIS_PT_organize,
    JARVIS_PT_export,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.jarvis_prefix = bpy.props.StringProperty(
        name="Prefijo", description="Prefijo personalizado, por ejemplo SM_")


def unregister():
    del bpy.types.Scene.jarvis_prefix
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()