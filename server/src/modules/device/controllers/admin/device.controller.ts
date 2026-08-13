import { Post, Put, Body } from '@nestjs/common';
import { ApiTags, ApiOperation, ApiBody } from '@nestjs/swagger';
import { CrudController, CrudControllerFactory } from '@/common/crud';
import { ApiResult } from '@/common/decorators';
import { Perms } from '@/common/decorators/perms.decorator';
import { DeviceService } from '../../services/device.service';
import { DeviceVo } from '../../vo/device.vo';
import { CreateDeviceDto, UpdateDeviceDto } from '../../dto/device.dto';

/**
 * 设备管理控制器
 *
 * 通过 CrudController 自动生成标准 CRUD 路由（list/detail/delete/batch-delete），
 * 重写 add/update 方法以注入 DTO 校验（基类 body 为 any，无校验）。
 */
@ApiTags('设备管理')
@CrudController({
  prefix: 'admin/device',
  api: ['add', 'delete', 'update', 'info', 'list', 'page'],
  pageQueryOp: {
    keyWordLikeFields: ['name', 'code'],
    fieldEq: ['type', 'status'],
  },
})
export class DeviceController extends CrudControllerFactory(DeviceVo) {
  constructor(private readonly deviceService: DeviceService) {
    super(deviceService);
  }

  /**
   * 新增设备
   * 重写基类方法以注入 CreateDeviceDto 校验
   */
  @Post('add')
  @Perms('add')
  @ApiOperation({ summary: '新增设备' })
  @ApiBody({ type: CreateDeviceDto, description: '设备创建参数' })
  @ApiResult(DeviceVo)
  async add(@Body() body: CreateDeviceDto) {
    return this.ok(await this.service.add(body));
  }

  /**
   * 更新设备
   * 重写基类方法以注入 UpdateDeviceDto 校验
   */
  @Put('update')
  @Perms('update')
  @ApiOperation({ summary: '更新设备（body 须含 id）' })
  @ApiBody({ type: UpdateDeviceDto, description: '设备更新参数' })
  @ApiResult(DeviceVo)
  async update(@Body() body: UpdateDeviceDto) {
    const { id, ...data } = body;
    return this.ok(await this.service.update(id, data));
  }
}
